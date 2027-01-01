/* Runner-only observer for the monotonic times returned to the main browser thread. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

enum { LIMIT = 262144 };
struct capture {
    uint64_t count;
    uint64_t dropped;
    uint64_t time[LIMIT];
};

static int (*next_clock)(clockid_t, struct timespec *);
static struct capture *record;
static __thread int main_thread;

static void child_after_fork(void) {
    main_thread = 0;
}

__attribute__((constructor)) static void begin(void) {
    next_clock = dlsym(RTLD_NEXT, "clock_gettime");
    const char *value = getenv("SANDERLING_NAV_FD");
    if (!value || !next_clock)
        _exit(110);
    char *end = NULL;
    long fd = strtol(value, &end, 10);
    if (*end || fd < 3 || fd > 1048576)
        _exit(111);
    record = mmap(NULL, sizeof(*record), PROT_READ | PROT_WRITE, MAP_SHARED, (int)fd, 0);
    if (record == MAP_FAILED)
        _exit(112);
    close((int)fd);
    /* Descendants execute with their normal environment and empty diagnostic descriptor set. */
    unsetenv("LD_PRELOAD");
    unsetenv("SANDERLING_NAV_FD");
    if (pthread_atfork(NULL, NULL, child_after_fork) != 0)
        _exit(113);
    main_thread = 1;
}

int clock_gettime(clockid_t which, struct timespec *out) {
    int result = next_clock ? next_clock(which, out) : (int)syscall(SYS_clock_gettime, which, out);
    if (main_thread && which == CLOCK_MONOTONIC && result == 0) {
        uint64_t i = record->count;
        if (i < LIMIT) {
            record->time[i] = (uint64_t)out->tv_sec * UINT64_C(1000000000) + (uint64_t)out->tv_nsec;
            record->count = i + 1;
        } else {
            ++record->dropped;
        }
    }
    return result;
}
