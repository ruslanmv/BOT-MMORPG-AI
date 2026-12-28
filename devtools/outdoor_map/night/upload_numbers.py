import sys
from huggingface_hub import HfApi

api = HfApi()
for local, remote in zip(sys.argv[1::2], sys.argv[2::2]):
    api.upload_file(
        path_or_fileobj=local,
        path_in_repo=remote,
        repo_id="ruslanmv/bot-mmorpg-ai-handoff",
        repo_type="dataset",
        commit_message="PC night: numbers only (" + remote + ")",
    )
    print("uploaded", remote)
