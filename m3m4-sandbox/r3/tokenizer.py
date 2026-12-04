"""Offline, hash-pinned Qwen tokenizer. Never downloads or estimates model tokens."""
from hashlib import sha256
from pathlib import Path
import yaml
FILES=('tokenizer.json','tokenizer_config.json','vocab.json','merges.txt')

def load(folder=None):
    root=Path(__file__).resolve().parents[2]
    profile=yaml.safe_load((root/'configs/model_profile.yaml').read_text())
    info=dict(model=profile['repo'],revision=profile['revision'],status='MISSING',files={n:profile['weight_sha256'][n] for n in FILES},local_files_only=True)
    folder=Path(folder) if folder else Path.home()/'.cache/huggingface/hub'/('models--'+profile['repo'].replace('/','--'))/'snapshots'/profile['revision']
    if not folder.is_dir() or any(not (folder/n).is_file() for n in FILES):return None,info
    if any(sha256((folder/n).read_bytes()).hexdigest()!=info['files'][n] for n in FILES):raise ValueError('tokenizer fingerprint mismatch')
    from transformers import AutoTokenizer
    tokenizer=AutoTokenizer.from_pretrained(str(folder),local_files_only=True,trust_remote_code=False)
    info['status']='AVAILABLE';return tokenizer,info

def count(tokenizer,messages):
    if tokenizer is None:return None
    ids=tokenizer.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
    return len(ids['input_ids'] if isinstance(ids,dict) else ids)
