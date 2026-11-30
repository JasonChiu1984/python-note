from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from configuration_governance.loader import ConfigError, expired_flags
from configuration_governance.report import write_config_report
from configuration_governance.testing import make_loader, make_secret_file


class ConfigurationGovernanceTests(unittest.TestCase):
    def test_env_overrides_defaults(self) -> None:
        loaded = make_loader().load(env={"APP_API_TOKEN": "env-token", "APP_PORT": "9100"})
        self.assertEqual(loaded.config.port, 9100)
        self.assertEqual(loaded.source_map["port"], "env")

    def test_secret_file_overrides_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            secret_path = make_secret_file(Path(tmpdir) / "secrets.json", token="secret-token", port=9300)
            loaded = make_loader().load(
                env={"APP_API_TOKEN": "env-token", "APP_PORT": "9100"},
                secret_file=secret_path,
            )
        self.assertEqual(loaded.config.api_token, "secret-token")
        self.assertEqual(loaded.config.port, 9300)
        self.assertEqual(loaded.source_map["api_token"], "secret_file")

    def test_cli_overrides_secret_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            secret_path = make_secret_file(Path(tmpdir) / "secrets.json", token="secret-token", port=9300)
            loaded = make_loader().load(
                secret_file=secret_path,
                cli_overrides={"port": 9400, "write_enabled": True},
            )
        self.assertEqual(loaded.config.port, 9400)
        self.assertTrue(loaded.config.write_enabled)
        self.assertEqual(loaded.source_map["port"], "cli")

    def test_missing_token_fails_fast(self) -> None:
        with self.assertRaises(ConfigError):
            make_loader().load()

    def test_invalid_port_is_rejected(self) -> None:
        with self.assertRaises(ConfigError):
            make_loader().load(env={"APP_API_TOKEN": "env-token", "APP_PORT": "70000"})

    def test_report_redacts_secret(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            secret_path = make_secret_file(Path(tmpdir) / "secrets.json", token="secret-token")
            loaded = make_loader().load(secret_file=secret_path)
            target = Path(tmpdir) / "config_report.json"
            write_config_report(target, loaded)
            payload = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(payload["effective_values"]["api_token"], "***REDACTED***")
        self.assertEqual(payload["source_map"]["api_token"], "secret_file")


    def test_non_finite_timeout_is_rejected(self) -> None:
        # float("nan") parses, and NaN <= 0 is False, so a "<= 0" check alone lets it through.
        for raw in ("nan", "inf", "-inf"):
            with self.subTest(raw=raw), self.assertRaises(ConfigError):
                make_loader().load(env={"APP_API_TOKEN": "env-token", "APP_REQUEST_TIMEOUT_SECONDS": raw})

    def test_non_integer_port_is_rejected(self) -> None:
        for raw in (9400.9, True, "80a"):
            with self.subTest(raw=raw), self.assertRaises(ConfigError):
                make_loader().load(env={"APP_API_TOKEN": "env-token"}, cli_overrides={"port": raw})

    def test_unknown_secret_file_key_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            secret_path = Path(tmpdir) / "secrets.json"
            secret_path.write_text(json.dumps({"api_token": "secret-token", "prot": 9500}), encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, "unknown secret_file keys: prot"):
                make_loader().load(secret_file=secret_path)

    def test_unknown_cli_key_is_rejected(self) -> None:
        with self.assertRaisesRegex(ConfigError, "unknown cli keys: request_timeout_secs"):
            make_loader().load(env={"APP_API_TOKEN": "env-token"}, cli_overrides={"request_timeout_secs": 1})

    def test_invalid_flag_expiry_is_rejected(self) -> None:
        flags = json.dumps({"new_parser": {"enabled": True, "expires_on": "2026/06/30"}})
        with self.assertRaises(ConfigError):
            make_loader().load(env={"APP_API_TOKEN": "env-token", "APP_FEATURE_FLAGS_JSON": flags})

    def test_expired_enabled_flag_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            secret_path = make_secret_file(Path(tmpdir) / "secrets.json", token="secret-token")
            loaded = make_loader().load(secret_file=secret_path)
            self.assertEqual(expired_flags(loaded.config, date(2026, 6, 30)), [])
            self.assertEqual(expired_flags(loaded.config, date(2026, 7, 1)), ["new_parser"])
            target = Path(tmpdir) / "config_report.json"
            write_config_report(target, loaded, as_of=date(2026, 7, 1))
            payload = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(payload["expired_flags"], ["new_parser"])
        self.assertEqual(payload["flag_check_date"], "2026-07-01")

if __name__ == "__main__":
    unittest.main()
