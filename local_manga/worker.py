"""Commande appelée uniquement par l'application ou l'installateur local."""
import argparse
import json
from pathlib import Path
import sys
import platform
import traceback
from importlib.metadata import PackageNotFoundError, version

# Compatible avec l'exécution directe depuis un dossier contenant des espaces.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import MODEL_ID, REVISION, MangaEngine, download_model


def failure_details(error, engine):
    """Trace technique sans lignes de code, variables locales ni chemins complets."""
    runtime = {'Python': platform.python_version(), 'GPU': engine.device_name,
               'Modèle': MODEL_ID, 'Révision': REVISION}
    for package in ('torch', 'torch-directml', 'diffusers', 'transformers'):
        try:
            runtime[package] = version(package)
        except PackageNotFoundError:
            runtime[package] = 'absent'
    frames = [{'file': Path(frame.filename).name, 'line': frame.lineno, 'function': frame.name}
              for frame in traceback.extract_tb(error.__traceback__)[-8:]]
    return {'ok': False, 'error': str(error)[:4096], 'error_type': type(error).__name__,
            'stage': engine.stage, 'runtime': runtime, 'frames': frames}


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--download', action='store_true')
    group.add_argument('--check', action='store_true')
    group.add_argument('--request', type=Path)
    args = parser.parse_args()
    if args.download:
        download_model()
        return
    if args.check:
        import torch
        import torch_directml
        device = torch_directml.device()
        print('GPU :', torch_directml.device_name(0))
        sample = torch.ones(2).to(device)
        assert (sample + sample).cpu().tolist() == [2.0, 2.0]
        print('Test DirectML OK')
        return
    payload = json.loads(args.request.read_text(encoding='utf-8'))
    response = Path(payload['response'])
    engine = MangaEngine()
    try:
        duration = engine.transform(payload['source'], payload['output'], payload['prompt'],
                                    resolution=payload.get('resolution', 512), steps=payload.get('steps', 20))
        result = {'ok': True, 'seconds': round(duration, 2)}
    except Exception as error:
        result = failure_details(error, engine)
    response.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    if not result['ok']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
