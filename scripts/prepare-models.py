"""One-time, explicit download. The application itself loads local files only."""
import argparse
from huggingface_hub import snapshot_download


MODELS = {
    'minilm': ('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2', 'e8f8c211226b894fcb81acc59f3b34ba3efd5f42'),
    'qwen': ('Qwen/Qwen2.5-0.5B-Instruct', '7ae557604adf67be50417f59c2c2f167def9a775'),
}

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--with-generator', action='store_true')
    args = parser.parse_args()
    for name, (repo, revision) in MODELS.items():
        if name == 'qwen' and not args.with_generator:
            continue
        snapshot_download(repo, revision=revision, local_dir=f'runtime/models/{name}', token=False,
                          allow_patterns=['*.json', 'model.safetensors', 'sentencepiece.bpe.model', 'merges.txt'])
