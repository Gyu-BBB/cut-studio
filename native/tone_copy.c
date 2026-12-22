// App-owned single-frame byte-domain RGB effect. No filesystem or plugin API.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <ctype.h>

#define MAX_EDGE 512

static size_t edge(const char *str) {
    size_t n = 0;
    if (!*str) return 0;
    while (*str) {
        if (!isdigit((unsigned char)*str)) return 0;
        n = n * 10 + (unsigned)(*str++ - '0');
        if (n > MAX_EDGE) return 0;
    }
    return n;
}

int main(int argc, char **argv) {
    if (argc != 4) return 64;
    const int mono = strcmp(argv[1], "mono") == 0;
    const int contrast = strcmp(argv[1], "contrast") == 0;
    if (!mono && !contrast && strcmp(argv[1], "neutral") != 0) return 64;
    size_t w = edge(argv[2]), h = edge(argv[3]);
    if (!w || !h) return 64;
    size_t bytes = 4 * w * h;
    uint8_t *rgba = malloc(bytes);
    if (!rgba) return 70;
    if (fread(rgba, 1, bytes, stdin) != bytes || fgetc(stdin) != EOF || ferror(stdin)) {
        free(rgba);
        return 64;
    }
    if (mono) for (size_t i = 0; i < bytes; i += 4) {
        unsigned y = 2126u * rgba[i] + 7152u * rgba[i+1] + 722u * rgba[i+2];
        rgba[i] = rgba[i+1] = rgba[i+2] = (uint8_t)((y + 5000u) / 10000u);
    }
    if (contrast) for (size_t i = 0; i < bytes; i += 4) {
        for (size_t ch = 0; ch < 3; ++ch) {
            int code = 5 * (int)rgba[i+ch] - 126;
            rgba[i+ch] = (uint8_t)(code <= 0 ? 0 : code >= 1020 ? 255 : code / 4);
        }
    }
    int ok = fwrite(rgba, 1, bytes, stdout) == bytes && fflush(stdout) == 0;
    free(rgba);
    return ok ? 0 : 70;
}
