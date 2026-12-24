"""Separate fixed opt-in native wrapped-source AAF acceptance entrypoint."""
from qa.guarded_aaf_http import main

if __name__=='__main__':main(wrapped=True)
