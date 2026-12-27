/*
 * Native Wayland ext_idle_notifier_v1 client (loaded dynamically via dlopen("libwayland-client.so.0")).
 * Detects user input activity (resume / non-idle) without ever touching or reading keyboard devices.
 */

#define _GNU_SOURCE
#include <dlfcn.h>
#include <poll.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

struct wl_display;
struct wl_proxy;

struct wl_message {
    const char *name;
    const char *signature;
    const struct wl_interface **types;
};

struct wl_interface {
    const char *name;
    int version;
    int method_count;
    const struct wl_message *methods;
    int event_count;
    const struct wl_message *events;
};

union wl_argument {
    int32_t i;
    uint32_t u;
    int32_t f;
    const char *s;
    void *o;
    uint32_t n;
    void *a;
    int32_t h;
};

/* Function pointers resolved from libwayland-client.so.0 */
typedef struct wl_display *(*fn_display_connect)(const char *);
typedef void (*fn_display_disconnect)(struct wl_display *);
typedef int (*fn_display_roundtrip)(struct wl_display *);
typedef int (*fn_display_dispatch)(struct wl_display *);
typedef int (*fn_display_dispatch_pending)(struct wl_display *);
typedef int (*fn_display_flush)(struct wl_display *);
typedef int (*fn_display_get_fd)(struct wl_display *);
typedef int (*fn_proxy_add_listener)(struct wl_proxy *, void (**)(void), void *);
typedef void (*fn_proxy_destroy)(struct wl_proxy *);
typedef struct wl_proxy *(*fn_proxy_marshal_array_flags)(
    struct wl_proxy *, uint32_t, const struct wl_interface *, uint32_t, uint32_t, union wl_argument *);

static fn_display_connect p_display_connect;
static fn_display_disconnect p_display_disconnect;
static fn_display_roundtrip p_display_roundtrip;
static fn_display_dispatch p_display_dispatch;
static fn_display_dispatch_pending p_display_dispatch_pending;
static fn_display_flush p_display_flush;
static fn_display_get_fd p_display_get_fd;
static fn_proxy_add_listener p_proxy_add_listener;
static fn_proxy_destroy p_proxy_destroy;
static fn_proxy_marshal_array_flags p_proxy_marshal_array_flags;
static const struct wl_interface *p_wl_registry_interface;
static const struct wl_interface *p_wl_seat_interface;
static void *g_wl_lib = NULL;

/* ext_idle_notification_v1 & ext_idle_notifier_v1 standard Wayland interfaces */
static const struct wl_interface *null_types[3] = { NULL, NULL, NULL };

static const struct wl_message notif_requests[] = {
    { "destroy", "", null_types },
};
static const struct wl_message notif_events[] = {
    { "idled", "", null_types },
    { "resumed", "", null_types },
};
static const struct wl_interface ext_idle_notification_v1_iface = {
    "ext_idle_notification_v1", 2,
    1, notif_requests,
    2, notif_events,
};

static const struct wl_interface *notifier_req_types[3] = {
    &ext_idle_notification_v1_iface, NULL, NULL /* patched to p_wl_seat_interface at runtime */
};
static const struct wl_message notifier_requests[] = {
    { "destroy", "", null_types },
    { "get_idle_notification", "nuo", notifier_req_types },
    { "get_input_idle_notification", "2nuo", notifier_req_types },
};
static const struct wl_interface ext_idle_notifier_v1_iface = {
    "ext_idle_notifier_v1", 2,
    3, notifier_requests,
    0, NULL,
};

static pthread_mutex_t g_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_t g_thread;
static int g_running = 0;
static int g_wake_pipe[2] = { -1, -1 };
static int g_timeout_ms = 180;
static _Atomic int g_active = 0;
static _Atomic int g_version = 0;
static _Atomic int g_is_idle = 0;
static _Atomic uint64_t g_resumes = 0;

struct wl_state {
    struct wl_display *dpy;
    struct wl_proxy *registry;
    struct wl_proxy *seat;
    struct wl_proxy *notifier;
    uint32_t notifier_ver;
    struct wl_proxy *notif;
};

static void on_idled(void *data, struct wl_proxy *proxy) {
    (void)data; (void)proxy;
    atomic_store(&g_is_idle, 1);
}

static void on_resumed(void *data, struct wl_proxy *proxy) {
    (void)data; (void)proxy;
    atomic_store(&g_is_idle, 0);
    atomic_fetch_add(&g_resumes, 1);
}

static void (*notif_listener[2])(void) = {
    (void (*)(void))on_idled,
    (void (*)(void))on_resumed,
};

static void on_global(void *data, struct wl_proxy *reg, uint32_t name, const char *iface, uint32_t ver) {
    struct wl_state *st = (struct wl_state *)data;
    if (strcmp(iface, "wl_seat") == 0 && !st->seat) {
        union wl_argument args[4];
        args[0].u = name;
        args[1].s = p_wl_seat_interface->name;
        args[2].u = 1;
        args[3].o = NULL;
        st->seat = p_proxy_marshal_array_flags(reg, 0 /* bind */, p_wl_seat_interface, 1, 0, args);
    } else if (strcmp(iface, "ext_idle_notifier_v1") == 0 && !st->notifier) {
        uint32_t bind_ver = ver >= 2 ? 2 : 1;
        union wl_argument args[4];
        args[0].u = name;
        args[1].s = ext_idle_notifier_v1_iface.name;
        args[2].u = bind_ver;
        args[3].o = NULL;
        st->notifier = p_proxy_marshal_array_flags(reg, 0 /* bind */, &ext_idle_notifier_v1_iface, bind_ver, 0, args);
        st->notifier_ver = bind_ver;
    }
}

static void on_global_remove(void *data, struct wl_proxy *reg, uint32_t name) {
    (void)data; (void)reg; (void)name;
}

static void (*reg_listener[2])(void) = {
    (void (*)(void))on_global,
    (void (*)(void))on_global_remove,
};

static int load_wayland_syms(void) {
    if (g_wl_lib) return 1;
    g_wl_lib = dlopen("libwayland-client.so.0", RTLD_LAZY | RTLD_LOCAL);
    if (!g_wl_lib) return 0;
    p_display_connect = (fn_display_connect)dlsym(g_wl_lib, "wl_display_connect");
    p_display_disconnect = (fn_display_disconnect)dlsym(g_wl_lib, "wl_display_disconnect");
    p_display_roundtrip = (fn_display_roundtrip)dlsym(g_wl_lib, "wl_display_roundtrip");
    p_display_dispatch = (fn_display_dispatch)dlsym(g_wl_lib, "wl_display_dispatch");
    p_display_dispatch_pending = (fn_display_dispatch_pending)dlsym(g_wl_lib, "wl_display_dispatch_pending");
    p_display_flush = (fn_display_flush)dlsym(g_wl_lib, "wl_display_flush");
    p_display_get_fd = (fn_display_get_fd)dlsym(g_wl_lib, "wl_display_get_fd");
    p_proxy_add_listener = (fn_proxy_add_listener)dlsym(g_wl_lib, "wl_proxy_add_listener");
    p_proxy_destroy = (fn_proxy_destroy)dlsym(g_wl_lib, "wl_proxy_destroy");
    p_proxy_marshal_array_flags = (fn_proxy_marshal_array_flags)dlsym(g_wl_lib, "wl_proxy_marshal_array_flags");
    p_wl_registry_interface = (const struct wl_interface *)dlsym(g_wl_lib, "wl_registry_interface");
    p_wl_seat_interface = (const struct wl_interface *)dlsym(g_wl_lib, "wl_seat_interface");
    if (!p_display_connect || !p_display_disconnect || !p_display_roundtrip || !p_display_dispatch ||
        !p_display_dispatch_pending || !p_display_flush || !p_display_get_fd ||
        !p_proxy_add_listener || !p_proxy_destroy || !p_proxy_marshal_array_flags ||
        !p_wl_registry_interface || !p_wl_seat_interface) {
        dlclose(g_wl_lib);
        g_wl_lib = NULL;
        return 0;
    }
    notifier_req_types[2] = p_wl_seat_interface;
    return 1;
}

static void *wl_idle_thread(void *arg) {
    (void)arg;
    struct wl_state st;
    memset(&st, 0, sizeof(st));

    st.dpy = p_display_connect(NULL);
    if (!st.dpy) return NULL;

    union wl_argument reg_args[1];
    reg_args[0].o = NULL;
    st.registry = p_proxy_marshal_array_flags(
        (struct wl_proxy *)st.dpy, 1 /* wl_display::get_registry */, p_wl_registry_interface, 1, 0, reg_args);
    if (!st.registry) {
        p_display_disconnect(st.dpy);
        return NULL;
    }
    p_proxy_add_listener(st.registry, reg_listener, &st);
    p_display_roundtrip(st.dpy);

    if (st.seat && st.notifier) {
        uint32_t opcode = st.notifier_ver >= 2 ? 2 /* get_input_idle_notification */ : 1 /* get_idle_notification */;
        union wl_argument args[3];
        args[0].o = NULL;
        args[1].u = (uint32_t)g_timeout_ms;
        args[2].o = st.seat;
        st.notif = p_proxy_marshal_array_flags(
            st.notifier, opcode, &ext_idle_notification_v1_iface, st.notifier_ver, 0, args);
        if (st.notif) {
            p_proxy_add_listener(st.notif, notif_listener, &st);
            p_display_flush(st.dpy);
            atomic_store(&g_version, (int)st.notifier_ver);
            atomic_store(&g_active, 1);

            int wl_fd = p_display_get_fd(st.dpy);
            struct pollfd fds[2];
            fds[0].fd = wl_fd;
            fds[0].events = POLLIN;
            fds[1].fd = g_wake_pipe[0];
            fds[1].events = POLLIN;

            while (1) {
                p_display_dispatch_pending(st.dpy);
                if (p_display_flush(st.dpy) < 0) break;
                int rc = poll(fds, 2, -1);
                if (rc < 0) break;
                if (fds[1].revents & (POLLIN | POLLHUP | POLLERR)) break;
                if (fds[0].revents & (POLLHUP | POLLERR)) break;
                if (fds[0].revents & POLLIN) {
                    if (p_display_dispatch(st.dpy) < 0) break;
                }
            }
            atomic_store(&g_active, 0);
            atomic_store(&g_version, 0);
            union wl_argument empty[1];
            memset(empty, 0, sizeof(empty));
            p_proxy_marshal_array_flags(st.notif, 0 /* destroy */, NULL, st.notifier_ver, 1 /* WL_MARSHAL_FLAG_DESTROY */, empty);
        }
    }

    if (st.notifier) p_proxy_destroy(st.notifier);
    if (st.seat) p_proxy_destroy(st.seat);
    if (st.registry) p_proxy_destroy(st.registry);
    p_display_disconnect(st.dpy);
    return NULL;
}

int wl_idle_start(int timeout_ms) {
    pthread_mutex_lock(&g_mu);
    if (g_running) {
        pthread_mutex_unlock(&g_mu);
        return atomic_load(&g_active);
    }
    if (!load_wayland_syms()) {
        pthread_mutex_unlock(&g_mu);
        return 0;
    }
    if (pipe(g_wake_pipe) != 0) {
        pthread_mutex_unlock(&g_mu);
        return 0;
    }
    g_timeout_ms = timeout_ms > 50 ? timeout_ms : 180;
    atomic_store(&g_active, 0);
    atomic_store(&g_version, 0);
    atomic_store(&g_is_idle, 0);
    atomic_store(&g_resumes, 0);
    if (pthread_create(&g_thread, NULL, wl_idle_thread, NULL) == 0) {
        g_running = 1;
    } else {
        close(g_wake_pipe[0]);
        close(g_wake_pipe[1]);
        g_wake_pipe[0] = g_wake_pipe[1] = -1;
    }
    pthread_mutex_unlock(&g_mu);
    return g_running;
}

int wl_idle_is_active(void) {
    return atomic_load(&g_active);
}

int wl_idle_version(void) {
    return atomic_load(&g_version);
}

uint64_t wl_idle_poll(int *out_is_idle) {
    if (out_is_idle) *out_is_idle = atomic_load(&g_is_idle);
    return atomic_load(&g_resumes);
}

void wl_idle_stop(void) {
    pthread_mutex_lock(&g_mu);
    if (g_running) {
        if (g_wake_pipe[1] >= 0) {
            char b = 1;
            ssize_t _w = write(g_wake_pipe[1], &b, 1);
            (void)_w;
        }
        pthread_join(g_thread, NULL);
        if (g_wake_pipe[0] >= 0) close(g_wake_pipe[0]);
        if (g_wake_pipe[1] >= 0) close(g_wake_pipe[1]);
        g_wake_pipe[0] = g_wake_pipe[1] = -1;
        g_running = 0;
        atomic_store(&g_active, 0);
    }
    pthread_mutex_unlock(&g_mu);
}
