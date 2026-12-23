# UPSTREAM — vendored third-party payload libraries

The R2J1 WASM build compiles these unmodified upstream sources so that the
payload coders are byte-identical to the ones Python's stdlib links:

| library | version | source tarball sha256 | upstream |
|---|---|---|---|
| zlib | 1.3.1 | `9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23` | https://github.com/madler/zlib/releases/download/v1.3.1/zlib-1.3.1.tar.gz |
| bzip2 (libbz2) | 1.0.8 | `ab5a03176ee106d3f0fa90e381da478ddae405918153cca248e682cd0c4a2269` | https://sourceware.org/pub/bzip2/bzip2-1.0.8.tar.gz |
| XZ Utils (liblzma) | 5.8.1 | `507825b599356c10dca1cd720c9d0d0c9d5400b9de300af00e4d1ea150795543` | https://github.com/tukaani-project/xz/releases/download/v5.8.1/xz-5.8.1.tar.gz |

License notes: zlib (Zlib license), bzip2 (BSD-like), XZ Utils/liblzma (0BSD /
LGPL-2.1+; liblzma is 0BSD in 5.8.x). The port itself is GPL-3.0-or-later.

The native test build links the system libraries of the same versions
(zlib 1.3.1, libbz2 1.0.8, liblzma 5.8.1 on this machine) which is what makes
`tests/cross_check.py` and `tests/cross_check_wasm.py` valid byte-identity
proofs against the Python RAW2-J1 reference.
