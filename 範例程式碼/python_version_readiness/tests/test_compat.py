import unittest

from version_readiness.compat import (
    BLOCKING_CI,
    PREVIEW_CI,
    FeaturePolicy,
    RuntimeProfile,
    build_readiness_report,
)


class RuntimeReadinessTests(unittest.TestCase):
    def test_profile_version_label(self) -> None:
        profile = RuntimeProfile(3, 14, 5, "CPython")
        self.assertEqual(profile.version_label, "3.14.5")
        self.assertTrue(profile.at_least(3, 14))
        self.assertFalse(profile.at_least(3, 15))

    def test_policy_availability_uses_major_minor(self) -> None:
        policy = FeaturePolicy("demo", (3, 14), "use", "fallback")
        self.assertTrue(policy.available_on(RuntimeProfile(3, 14, 0, "CPython")))
        self.assertFalse(policy.available_on(RuntimeProfile(3, 13, 9, "CPython")))

    def test_report_contains_fallback_for_unavailable_features(self) -> None:
        report = build_readiness_report(
            RuntimeProfile(3, 13, 10, "CPython"),
            (FeaturePolicy("future_feature", (3, 14), "use it", "keep fallback"),),
        )
        self.assertEqual(report["runtime"], "3.13.10")
        self.assertEqual(report["features"][0]["action"], "keep fallback")
        self.assertFalse(report["features"][0]["available"])

    def test_315_features_follow_minor_version(self) -> None:
        on_315 = build_readiness_report(RuntimeProfile(3, 15, 2, "CPython"))
        on_314 = build_readiness_report(RuntimeProfile(3, 14, 6, "CPython"))
        names = ("builtin_frozendict", "explicit_lazy_imports")
        for report, expected in ((on_315, True), (on_314, False)):
            flags = {f["name"]: f["available"] for f in report["features"]}
            self.assertEqual([flags[n] for n in names], [expected, expected])

    def test_released_versions_are_not_left_in_preview(self) -> None:
        self.assertTrue(all(v.endswith("-dev") for v in PREVIEW_CI))
        self.assertFalse(any(v.endswith("-dev") for v in BLOCKING_CI))
        self.assertFalse(set(BLOCKING_CI) & {v.removesuffix("-dev") for v in PREVIEW_CI})

    def test_baseline_matches_oldest_blocking_lane(self) -> None:
        self.assertFalse(build_readiness_report(RuntimeProfile(3, 12, 9, "CPython"))["supported_baseline"])
        self.assertTrue(build_readiness_report(RuntimeProfile(3, 13, 0, "CPython"))["supported_baseline"])


if __name__ == "__main__":
    unittest.main()
