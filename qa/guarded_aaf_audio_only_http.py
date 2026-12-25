"""Separate fixed opt-in native metadata-only audio-only AAF acceptance."""
from qa.guarded_aaf_http import main

if __name__=='__main__':main(audio_only=True)
