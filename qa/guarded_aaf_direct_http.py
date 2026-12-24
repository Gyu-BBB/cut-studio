"""Separate fixed opt-in native AAF direct-cut acceptance entrypoint."""
from qa.guarded_aaf_http import main

if __name__=='__main__':main(direct=True)
