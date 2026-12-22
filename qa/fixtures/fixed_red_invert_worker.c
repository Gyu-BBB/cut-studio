/* QA only: one fixed RGB8 operation, not a loader or user-supplied program. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

enum { MAX_EDGE = 64, CHANNELS = 3, INPUT_ERROR = 64, QA_REJECT = 70, IO_ERROR = 74 };

static size_t edge(const char *s) {
    if (s[0] < '1' || s[0] > '9') return 0;
    size_t value = (size_t)(s[0] - '0');
    if (s[1] != '\0') {
        if (s[1] < '0' || s[1] > '9' || s[2] != '\0') return 0;
        value = value * 10 + (size_t)(s[1] - '0');
    }
    return value <= MAX_EDGE ? value : 0;
}

int main(int argc, char *argv[]) {
    if (argc != 6 || strcmp(argv[1], "--rgb8-width") || strcmp(argv[3], "--rgb8-height")) return INPUT_ERROR;
    const size_t w = edge(argv[2]), h = edge(argv[4]);
    const int reject = strcmp(argv[5], "--qa-reject-result") == 0;
    if (!w || !h || (!reject && strcmp(argv[5], "--transform"))) return INPUT_ERROR;

    unsigned char frame[MAX_EDGE * MAX_EDGE * CHANNELS];
    const size_t bytes = w * h * CHANNELS;
    if (fread(frame, 1, bytes, stdin) != bytes || fgetc(stdin) != EOF || ferror(stdin)) return INPUT_ERROR;
    for (size_t r = 0; r < bytes; r += CHANNELS) frame[r] = UINT8_MAX - frame[r];
    if (fwrite(frame, 1, bytes, stdout) != bytes || fflush(stdout) != 0) return IO_ERROR;
    /* Deliberate test return after producing a complete candidate. No crash. */
    return reject ? QA_REJECT : 0;
}
