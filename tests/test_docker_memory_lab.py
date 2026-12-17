"""Regression for the published shell experiment; no Docker daemon."""
from html import unescape
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile
import unittest


PAGE = Path(__file__).resolve().parents[1] / "python_docker_container_architecture.html"
MOCK = r'''
set +e
digest=sha256:$(printf '%064d' 1)
low=$(printf '%064d' 2); high=$(printf '%064d' 3)
docker(){
 shift 2; printf '%s\n' "$*" >>"$TRACE"
 case "$1" in
 build) [[ $SCENARIO == stale ]] && return 1; return 0;;
 image) [[ $2 == inspect ]] || return 99; echo "$digest";;
 run)
  [[ $* == *"$digest python -c"* ]] || return 99
  local file=''
  while (($#)); do if [[ $1 == --cidfile ]]; then file=$2; break; fi; shift; done
  [[ -n $file ]] || return 99
  if [[ $file == */24m/* ]]; then
   [[ $SCENARIO == missing ]] && return 125
   printf '%s' "$low" >"$file"
   [[ $SCENARIO == created ]] && return 125
   return 137
  fi
  printf '%s' "$high" >"$file"
  [[ $SCENARIO == nomarker ]] || echo 'allocated 33554432'
  return 0;;
 inspect)
  if [[ ${!#} == "$low" ]]; then
   case "$SCENARIO" in created) echo "$digest created 0 false";; sigkill) echo "$digest exited 137 false";; mismatch) echo "sha256:$(printf '%064d' 9) exited 137 true";; *) echo "$digest exited 137 true";; esac
  else
   [[ ${!#} == "$high" ]] || return 99
   echo "$digest exited 0 false"
  fi;;
 rm)
  local id=${!#}
  [[ $id == "$low" || $id == "$high" ]] || return 99
  if [[ $id == "$low" ]]; then folders=(docker-d2.*/24m); else folders=(docker-d2.*/96m); fi
  [[ -s ${folders[0]}/state.txt && -s ${folders[0]}/cli.exit ]] || return 99
  echo "$id";;
 *) return 98;;
 esac
}
source "$1"
'''


@unittest.skipUnless(shutil.which("bash"), "Bash is required")
class DockerMemoryLabTest(unittest.TestCase):
    def test_published_d2(self):
        section = PAGE.read_text(encoding="utf-8").split("<h3>D2｜", 1)[1].split("<h3>D3｜", 1)[0]
        code = unescape(re.search(r"<pre><code>(.*?)</code></pre>", section, re.S)[1])
        for case in ("stale", "created", "missing", "oom", "sigkill", "mismatch", "nomarker"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                script = root / "published.sh"
                script.write_text(code, encoding="utf-8")
                result = subprocess.run(
                    ["bash", "-c", MOCK, "test", str(script)], cwd=root, timeout=10,
                    env={**os.environ, "SCENARIO": case, "TRACE": str(root / "trace")},
                    text=True, capture_output=True, encoding="utf-8",
                )
                calls = (root / "trace").read_text().splitlines()
                self.assertEqual(result.returncode, int(case != "oom"), result.stderr)
                self.assertEqual(sum(line.startswith("run ") for line in calls), 0 if case == "stale" else 2)
                evidence, = root.glob("docker-d2.*")
                self.assertTrue((evidence / "build.log").exists())
                if case == "stale":
                    self.assertFalse((evidence / "image.id").exists())
                    continue
                self.assertEqual((evidence / "context").read_text().strip(), "default")
                self.assertEqual((evidence / "24m/cli.exit").read_text().strip(),
                                 "125" if case in {"created", "missing"} else "137")
                self.assertEqual((evidence / "96m/cli.exit").read_text().strip(), "0")
                if case == "oom":
                    self.assertIn("仍須以本輪群組", result.stdout)
                    self.assertIn("exited 137 true", (evidence / "24m/state.txt").read_text())
                    self.assertIn("allocated 33554432", (evidence / "96m/stdout").read_text())
                if case in {"missing", "mismatch"}:
                    self.assertEqual(sum(line.startswith("rm ") for line in calls), 1)


if __name__ == "__main__":
    unittest.main()
