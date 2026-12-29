"""The five LPIPS weights (legacy torch file) read with an unpickler that can build nothing but plain float tensors."""
import pickle, struct, sys, collections
import numpy as np
class U(pickle.Unpickler):
    def find_class(s, m, n):
        if (m, n) == ('collections', 'OrderedDict'): return collections.OrderedDict
        if (m, n) == ('torch._utils', '_rebuild_tensor_v2') or (m, n) == ('torch._utils', '_rebuild_tensor'): return lambda st, off, size, stride, *a: (st, size)
        if (m, n) == ('torch', 'FloatStorage'): return 'F'
        raise pickle.UnpicklingError(f'{m}.{n}')
    def persistent_load(s, p): return p[2]
f = open(sys.argv[1], 'rb'); [U(f).load() for _ in range(3)]; d = U(f).load(); keys = U(f).load(); st = {}
for k in keys: n = struct.unpack('<q', f.read(8))[0]; st[k] = np.frombuffer(f.read(4 * n), '<f4')
r = {n: st[k].reshape(size) for n, (k, size) in d.items()}; print({k: (v.shape, float(v.min()), float(v.max())) for k, v in r.items()}); np.savez(sys.argv[2], **r)
