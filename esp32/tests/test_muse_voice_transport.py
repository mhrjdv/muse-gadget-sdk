"""Check that the actual voice WebSocket framer submits one correctly masked TLS write."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class VoiceTransport(unittest.TestCase):
    def test_frame_sizes_and_write_count(self):
        source = (ROOT / "components/muse/muse_chat_session.cpp").read_text()
        start = source.index("static bool ws_send_binary(")
        framer = source[start:source.index("\n}", start) + 2]
        driver = r'''
#include <cassert>
#include <cstdint>
#include <cstring>
#include <vector>
#include "ws_mask.h"
using esp_tls_t = int;
static uint32_t esp_random() { return 0x12345678; }
static std::vector<uint8_t> wire;
static int writes;
static bool write_all(esp_tls_t *, const void *p, size_t n) {
    const auto *bytes = static_cast<const uint8_t *>(p);
    wire.insert(wire.end(), bytes, bytes + n);
    ++writes;
    return true;
}
''' + framer + r'''
int main() {
    for (size_t len : {0, 1, 125, 126, 512, 2640, 65535, 65536}) {
        std::vector<uint8_t> storage(16 + len, 0);
        auto *payload = storage.data() + 16;
        for (size_t i = 0; i < len; ++i) payload[i] = static_cast<uint8_t>(i);
        wire.clear();
        writes = 0;
        assert(ws_send_binary(nullptr, payload, len));
        assert(writes == 1 && wire[0] == 0x82);
        size_t ext = len < 126 ? 0 : len <= 65535 ? 2 : 8;
        assert(wire[1] == (0x80 | (ext == 0 ? len : ext == 2 ? 126 : 127)));
        size_t key = 2 + ext;
        assert(wire.size() == key + 4 + len);
        uint64_t value = 0;
        for (size_t i = 2; i < key; ++i) value = (value << 8) | wire[i];
        if (ext) assert(value == len);
        for (size_t i = 0; i < len; ++i)
            assert((wire[key + 4 + i] ^ wire[key + i % 4]) == static_cast<uint8_t>(i));
    }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            cpp = Path(tmp) / "framer.cpp"
            binary = Path(tmp) / "framer"
            cpp.write_text(driver)
            subprocess.run([*shlex.split(os.environ.get("CXX", "c++")), "-std=c++17",
                            "-fsanitize=address,undefined", "-I", str(ROOT / "main"),
                            str(cpp), "-o", str(binary)], check=True)
            subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    unittest.main()
