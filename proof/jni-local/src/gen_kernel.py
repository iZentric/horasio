# A MINIMAL BUT REAL .class FILE.
# Two public static native methods, no code, no fields. The JVM loads it the
# same way it loads any class; javac would produce exactly this structure.
import struct

def utf8(s): return s.encode()
def cp_utf8(s): return (1, utf8(s))
def cp_class(name_idx): return (7, name_idx)
def cp_str(s_idx): return (8, s_idx)

def build(cp, methods, this_name):
    """cp: list of (tag, payload). Returns bytes of a class file."""
    out = bytearray()
    out += struct.pack('>IHHH', 0xCAFEBABE, 0, 52, len(cp) + 1)  # Java 8
    for tag, payload in cp:
        out.append(tag)
        if tag in (1,):
            out += struct.pack('>H', len(payload)) + payload
        elif tag in (7, 8):
            out += struct.pack('>H', payload)
        else:
            raise ValueError(tag)
    # access_flags, this_class, super_class, interfaces
    out += struct.pack('>HHHH', 0x0021, this_name, 1, 0)  # ACC_PUBLIC|ACC_SUPER
    out += struct.pack('>H', 0)  # 0 fields
    out += struct.pack('>H', len(methods))
    for name_idx, desc_idx, flags in methods:
        out += struct.pack('>HHH', flags, name_idx, desc_idx)
        out += struct.pack('>H', 0)  # no attributes
    out += struct.pack('>H', 0)  # no class attributes
    return bytes(out)

# constant pool: 1=java/lang/Object, 2=Kernel
cp = [
    cp_utf8("java/lang/Object"),                        # 1
    cp_class(1),                                        # 2
    cp_utf8("Kernel"),                                  # 3
    cp_utf8("packetDeflate"),                           # 4
    cp_utf8("(Ljava/nio/ByteBuffer;ILjava/nio/ByteBuffer;)I"),  # 5
    cp_utf8("packetBound"),                             # 6
    cp_utf8("(I)I"),                                    # 7
]
this_class = len(cp) + 1
cp.append(cp_class(3))
data = build(cp, [(4, 5, 0x0109), (6, 7, 0x0109)], this_class)
# flags 0x0109 = ACC_PUBLIC|ACC_STATIC|ACC_NATIVE
open('/tmp/rt/invoke/Kernel.class', 'wb').write(data)
print("Kernel.class written:", len(data), "bytes")
