/* Stub implementations for Qt WASM threading functions.
 * Qt6 is built with -feature-thread but Pyodide runs single-threaded.
 * These stubs prevent infinite recursion from auto-generated Emscripten stubs.
 */

#include <errno.h>
#include <semaphore.h>
#include <sched.h>
#include <pthread.h>

int pthread_setschedparam(pthread_t thread, int policy,
                          const struct sched_param *param) {
    (void)thread; (void)policy; (void)param;
    return ENOSYS;
}

int sched_get_priority_max(int policy) {
    (void)policy;
    return 0;
}

int sched_get_priority_min(int policy) {
    (void)policy;
    return 0;
}

int sem_timedwait(sem_t *sem, const struct timespec *abs_timeout) {
    (void)sem; (void)abs_timeout;
    return -1;
}




