"""Entry point of a boot image: startup_header.startup_vaddr (u32 at offset 12).
Runners read it from the image instead of hard-coding it, because the entry moves
whenever the startup program changes size."""
import struct, sys

def ifs_entry(path):
    d = open(path, 'rb').read(16)
    if struct.unpack_from('<I', d, 0)[0] != 0x00ff7eeb:
        raise SystemExit('%s: not a QNX startup image' % path)
    return '0x%08x' % struct.unpack_from('<I', d, 12)[0]

if __name__ == '__main__':
    print(ifs_entry(sys.argv[1]))
