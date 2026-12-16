"""Mise à jour du paquet Ubuntu après la fermeture normale de l’interface."""

import os
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep

from ... import __version__
from ...config import data_dir

APP = Path('/usr/bin/myselfieai')
PAYLOAD = Path('/opt/myselfieai/app')
APPLY = Path('/usr/lib/myselfieai/apply-update')
PKEXEC = Path('/usr/bin/pkexec')


def installed_app():
    if Path(__file__).resolve().is_relative_to(PAYLOAD) and all(path.is_file() for path in (APP, APPLY, PKEXEC)):
        return APP
    return None


def schedule_update(installer, update, windowed):
    if installed_app() is None:
        raise RuntimeError('Installer le paquet Ubuntu MySelfieAI pour activer la mise à jour automatique.')
    arguments = [str(installer.resolve(strict=True)), update.digest, update.version, str(os.getpid()), str(int(windowed))]
    subprocess.Popen([sys.executable, '-I', '-c',
                      f'import sys; sys.path.insert(0, {str(PAYLOAD)!r}); '
                      'from myselfieai.platforms.linux.updates import run_update; run_update(*sys.argv[1:])',
                      *arguments], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def process_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def run_update(installer, digest, version, parent, windowed):
    deadline = monotonic() + 45
    parent = int(parent)
    while monotonic() < deadline and process_alive(parent):
        sleep(0.25)
    if process_alive(parent):
        return
    log = data_dir() / 'mise-a-jour.log'
    result = False
    try:
        with log.open('wb') as output:
            process = subprocess.run([str(PKEXEC), str(APPLY), installer, digest, __version__, version],
                                     stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT)
            result = process.returncode == 0
    finally:
        environment = os.environ.copy()
        environment['MYSELFIEAI_SKIP_UPDATE_ONCE'] = '1'
        if not result:
            environment['MYSELFIEAI_UPDATE_RESULT'] = 'failed'
        args = ['--windowed'] if windowed == '1' else []
        subprocess.Popen([str(APP), *args], env=environment, start_new_session=True)
