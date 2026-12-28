#!/usr/bin/env bash
# Build and test the exact local image before any push. No printer is contacted.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
IMAGE="${1:-ams-touch:ci}"
VERSION="$(cat VERSION)"
REVISION="$(git rev-parse HEAD)"

python3 - <<'PY'
import ast, pathlib, re, xml.etree.ElementTree as ET
version = pathlib.Path("VERSION").read_text().strip()
assert re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*)?", version), version
module = ast.parse(pathlib.Path("ams_touch/__init__.py").read_text())
values = [ast.literal_eval(node.value) for node in module.body if isinstance(node, ast.Assign)
          and any(isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets)]
assert values == [version], (values, version)
assert f'class="tag">{version}</span>' in pathlib.Path("ams_touch/static/index.html").read_text(), "UI badge must match VERSION"
assert re.search(r"(?m)^\s*image:\s*ams-touch:" + re.escape(version) + r"\s*$",
                 pathlib.Path("compose.yaml").read_text()), "Compose image tag must match VERSION"
template = ET.parse("packaging/unraid/ams-touch.xml").getroot()
assert template.tag == "Container" and template.get("version") == "2"
assert template.findtext("Repository") == "ghcr.io/mrkayveman/ams-touch:latest"
assert template.findtext("Privileged") == "false" and template.findtext("PostArgs") == "serve"
configs = template.findall("Config")
assert len({c.get("Target") for c in configs}) == len(configs)
assert all(len(c.attrib) == 9 for c in configs)
assert all(c.get("Mask") == "true" and not c.get("Default") for c in configs if "PASSWORD" in c.get("Target", ""))
expected = {"AMS_DIRECT_SCROLL":"true","AMS_FAST_COLOR":"true","AMS_FAST_READBACK":"true","AMS_ALT_SELECT":"true","AMS_ALT_HEX":"true","AMS_READBACK_SETTLE_SECONDS":"0.5","AMS_FAST_PROFILE":"true","AMS_DIRECT_HEX_ENTRY":"true","AMS_PROFILE_READY_POLL":"true","AMS_QUICK_TABS":"true"}
config = dict(line.split("=", 1) for line in pathlib.Path("config.example").read_text().splitlines() if line and not line.startswith("#") and "=" in line)
by_target = {c.get("Target"): c for c in configs}
for key, value in expected.items():
    assert config.get(key) == value, (key, "config.example mismatch")
    assert key not in by_target, (key, "low-level performance override should not be in the template")
assert set(by_target) == {"8080","/data","AMS_WEB_USER","AMS_WEB_PASSWORD"}, "Only basic Docker install settings belong in the template"
assert ET.parse("packaging/unraid/ca_profile.xml").getroot().findtext("Profile").strip()
ET.parse("packaging/unraid/icon.svg")
PY

"${PYTHON:-python3}" -m unittest discover -s tests -p 'test_prepare_mqtt_certificate.py'

docker build --platform linux/amd64 \
  --label "org.opencontainers.image.version=$VERSION" \
  --label "org.opencontainers.image.revision=$REVISION" \
  --tag "$IMAGE" .
test "$(docker image inspect "$IMAGE" --format '{{.Os}}/{{.Architecture}}')" = linux/amd64
test "$(docker image inspect "$IMAGE" --format '{{.Config.User}}')" = 10001:10001
test "$(docker image inspect "$IMAGE" --format '{{json .Config.Cmd}}')" = '["serve"]'

# Check actual image defaults (rather than the Dockerfile text) and an explicit compatibility override.
docker run --rm --network none --entrypoint python "$IMAGE" -c 'import os; expected={"AMS_DIRECT_SCROLL":"true","AMS_FAST_COLOR":"true","AMS_FAST_READBACK":"true","AMS_ALT_SELECT":"true","AMS_ALT_HEX":"true","AMS_READBACK_SETTLE_SECONDS":"0.5","AMS_FAST_PROFILE":"true","AMS_DIRECT_HEX_ENTRY":"true","AMS_PROFILE_READY_POLL":"true","AMS_QUICK_TABS":"true"}; assert all(os.environ.get(k)==v for k,v in expected.items()), "Performance defaults mismatch"'
docker run --rm --network none --entrypoint python -e AMS_DIRECT_HEX_ENTRY=false "$IMAGE" -c 'import os; assert os.environ["AMS_DIRECT_HEX_ENTRY"]=="false"'

# Existing regression suite with the built runtime dependencies, no network.
docker run --rm --network none --entrypoint python \
  -v "$PWD/tests:/app/tests:ro" -v "$PWD/scripts:/app/scripts:ro" \
  "$IMAGE" -m unittest discover -s tests -p 'test_*.py'

for test in test_search test_mode test_navigation test_idle_confirm test_telemetry_ui test_slot_notice test_settings_ui; do
  node "tests/$test.js"
done

# First-boot smoke check, default CMD, no host bind, no physical printer,
# no network other than loopback, only a throwaway local test password.
SMOKE=''
VOLUME=''
cleanup() {
  status=$?
  if [[ -n "$SMOKE" ]]; then
    if (( status != 0 )); then docker logs "$SMOKE" || true; fi
    docker rm -f "$SMOKE" >/dev/null 2>&1 || true
  fi
  if [[ -n "$VOLUME" ]]; then docker volume rm "$VOLUME" >/dev/null 2>&1 || true; fi
  return "$status"
}
trap cleanup EXIT
VOLUME="$(docker volume create)"
SMOKE="$(docker run -d --network none \
  --cap-drop ALL --security-opt no-new-privileges:true \
  --mount "type=volume,source=$VOLUME,target=/data" \
  -e AMS_WEB_USER=ci \
  -e AMS_WEB_PASSWORD=ci-only-disposable-password \
  -e AMS_MQTT_ENABLED=false \
  -e AMS_AUTO_READ_ON_START=false \
  "$IMAGE")"
docker exec -i "$SMOKE" python - <<'PY'
import base64, json, os, pathlib, time, urllib.error, urllib.request
assert (os.getuid(), os.getgid()) == (10001, 10001)
assert pathlib.Path("/app/LICENSE").is_file() and pathlib.Path("/app/THIRD_PARTY.md").is_file()
probe = pathlib.Path("/data/.ci-write-test")
probe.write_text("smoke")
assert probe.read_text() == "smoke"
probe.unlink()
root = "http://127.0.0.1:8080"
auth = {"Authorization": "Basic " + base64.b64encode(b"ci:ci-only-disposable-password").decode()}
for attempt in range(60):
    try:
        urllib.request.urlopen(root + "/", timeout=2)
    except urllib.error.HTTPError as error:
        assert error.code == 401, error.code
        break
    except OSError:
        time.sleep(0.5)
    else:
        raise AssertionError("WebUI unexpectedly accepted an unauthenticated request")
else:
    raise AssertionError("WebUI never became reachable")
def get(path):
    with urllib.request.urlopen(urllib.request.Request(root+path, headers=auth), timeout=3) as response:
        assert response.status == 200, (path, response.status)
        return response.read()
assert b"AMS-Touch" in get("/")
for asset in ("/app.js", "/app.css", "/mode.js", "/enhanced.css", "/settings", "/settings.js", "/settings.css"):
    assert get(asset), asset
state = json.loads(get("/api/state"))
assert state["slots"] == [] and state["job"]["state"] == "idle", state["job"]
assert state["settings_required"] is True
settings=json.loads(get("/api/settings")); assert not settings["configured"] and not settings["studio_password_set"] and "studio_password" not in settings
assert json.loads(get("/api/catalog")) == []
print("Image smoke test passed: authenticated UI, empty catalog, non-root writable data, no printer connection.")
PY
echo "Validated $IMAGE ($VERSION at $REVISION)."
