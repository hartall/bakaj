"""Zastepcze moduly, zeby panel dal sie wczytac na komputerze: systemowe z Linuksa oraz PIL i cryptography. Tylko do prob i testow."""
import base64, os, sys, types
from unittest import mock


class Fernet:
    """Udaje szyfrowanie; niczego nie chroni."""
    def __init__(self, k):
        self.k = k

    def encrypt(self, b):
        return base64.b64encode(self.k + b)

    def decrypt(self, b):
        return base64.b64decode(b)[len(self.k):]


def wstaw():
    if os.name == 'nt':
        for m in ('fcntl', 'pwd', 'grp', 'termios', 'resource'):
            sys.modules.setdefault(m, types.ModuleType(m))
        sys.modules['fcntl'].__dict__.update(flock=lambda *a: None, LOCK_EX=1, LOCK_NB=2)
        sys.modules['resource'].__dict__.update(getrlimit=lambda n: (1024, 4096), setrlimit=lambda *a: None, RLIMIT_NOFILE=7, RLIM_INFINITY=-1)
        os.getuid, os.sysconf = lambda: 1000, lambda n: 4096
    p = 'cryptography.hazmat.primitives'
    for m in ('PIL', 'cryptography', 'cryptography.fernet', 'cryptography.exceptions', 'cryptography.hazmat', p, p + '.ciphers', p + '.ciphers.aead', p + '.kdf', p + '.kdf.scrypt'):
        sys.modules[m] = mock.MagicMock()
    sys.modules['cryptography.fernet'].Fernet = Fernet
    sys.modules['cryptography.fernet'].InvalidToken = type('InvalidToken', (Exception,), {})
    sys.modules['cryptography.exceptions'].InvalidTag = type('InvalidTag', (Exception,), {})
