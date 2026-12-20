"""Use the same public fetcher with a separate lock and a larger dimension limit."""
from pathlib import Path as P
me=P(__file__).resolve().parent
src=(me.parent/'fetch.py').read_text()
assert src.count('r<1000000 and')==1
src=src.replace('r<1000000 and','r<2000000 and')
exec(compile(src,str(me/'fetch.py'),'exec'),dict(__file__=str(me/'fetch.py'),__name__='__main__'))
