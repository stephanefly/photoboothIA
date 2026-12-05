"""Commande appelée uniquement par l'application ou l'installateur local."""
import argparse
import json
from pathlib import Path
import sys

# Compatible avec l'exécution directe depuis un dossier contenant des espaces.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import MangaEngine, download_model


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
    try:
        duration = MangaEngine().transform(payload['source'], payload['output'], payload['prompt'])
        result = {'ok': True, 'seconds': round(duration, 2)}
    except Exception as error:
        result = {'ok': False, 'error': str(error)}
    response.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    if not result['ok']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
