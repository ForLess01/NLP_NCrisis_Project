import os
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.mark.parametrize('file_config', [False, True])
def test_start_preserves_server_credentials_and_offline_policy(tmp_path, file_config):
    root = Path(__file__).resolve().parents[1]
    launcher = tmp_path / 'scripts' / 'start.sh'
    launcher.parent.mkdir()
    shutil.copy(root / 'scripts' / 'start.sh', launcher)
    # Observe only the child process contract; never open a socket or use real keys.
    probe = tmp_path / '.venv' / 'bin' / 'python'
    probe.parent.mkdir(parents=True)
    probe.write_text("""#!/bin/sh
set -eu
test "$AI_GATEWAY_API_KEY" = from-shell
test "$NCRISIS_OLLAMA_ENABLED" = false
test "$HF_HUB_OFFLINE" = 1
test "$*" = "-m ncrisis serve --db runtime/workspace.sqlite --port 8076"
if [ "$EXPECT_FILES" = yes ]; then
    test "$NCRISIS_JEV_URL" = https://ai-gateway.vercel.sh/typesafe/v1/systemone
    test "$TYPESAFE_API_KEY" = local-only
fi
""")
    probe.chmod(0o700)
    if file_config:
        (tmp_path / '.env').write_text(
            'NCRISIS_JEV_URL=https://ai-gateway.vercel.sh/typesafe/v1/systemone\n'
            'AI_GATEWAY_API_KEY=from-file\nNCRISIS_OLLAMA_ENABLED=true\n')
        (tmp_path / '.env.local').write_text('TYPESAFE_API_KEY=local-only\n')
    env = {'PATH': os.environ['PATH'], 'HOME': str(tmp_path), 'AI_GATEWAY_API_KEY': 'from-shell',
           'EXPECT_FILES': 'yes' if file_config else 'no'}
    result = subprocess.run(['sh', str(launcher)], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert 'from-shell' not in result.stdout + result.stderr
    assert result.returncode == 0, result.stderr
