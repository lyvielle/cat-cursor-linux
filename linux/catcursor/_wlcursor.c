/*
 * Native Wayland ext_image_copy_capture_cursor_session_v1 client
 * (loaded dynamically via dlopen("libwayland-client.so.0")).
 *
 * Tracks exact cursor position per output via enter/leave/position events
 * WITHOUT creating any frame capture session, copying buffers, or triggering
 * screencast portals. Works on compositors supporting
 * ext_output_image_capture_source_manager_v1 + ext_image_copy_capture_manager_v1
 * (such as niri, Sway/wlroots, COSMIC).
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

static fn_display_connect c_display_connect;
static fn_display_disconnect c_display_disconnect;
static fn_display_roundtrip c_display_roundtrip;
static fn_display_dispatch c_display_dispatch;
static fn_display_dispatch_pending c_display_dispatch_pending;
static fn_display_flush c_display_flush;
static fn_display_get_fd c_display_get_fd;
static fn_proxy_add_listener c_proxy_add_listener;
static fn_proxy_destroy c_proxy_destroy;
static fn_proxy_marshal_array_flags c_proxy_marshal_array_flags;

static const struct wl_interface *c_wl_registry_iface;
static const struct wl_interface *c_wl_seat_iface;
static const struct wl_interface *c_wl_pointer_iface;
static const struct wl_interface *c_wl_output_iface;
static void *c_wl_lib = NULL;

/* Protocol interface definitions from ext-image-capture-source-v1 & ext-image-copy-capture-v1 */
static const struct wl_interface *c_null_types[4] = { NULL, NULL, NULL, NULL };

static const struct wl_message src_requests[] = {
    { "destroy", "", c_null_types },
};
static const struct wl_interface ext_image_capture_source_v1_iface = {
    "ext_image_capture_source_v1", 1,
    1, src_requests,
    0, NULL,
};

static const struct wl_interface *src_mgr_create_types[2] = {
    &ext_image_capture_source_v1_iface,
    NULL, /* patched to c_wl_output_iface */
};
static const struct wl_message src_mgr_requests[] = {
    { "create_source", "no", src_mgr_create_types },
    { "destroy", "", c_null_types },
};
static const struct wl_interface ext_output_image_capture_source_manager_v1_iface = {
    "ext_output_image_capture_source_manager_v1", 1,
    2, src_mgr_requests,
    0, NULL,
};

static const struct wl_message cur_sess_requests[] = {
    { "destroy", "", c_null_types },
    { "get_capture_session", "n", c_null_types },
};
static const struct wl_message cur_sess_events[] = {
    { "enter", "", c_null_types },
    { "leave", "", c_null_types },
    { "position", "ii", c_null_types },
    { "hotspot", "ii", c_null_types },
};
static const struct wl_interface ext_image_copy_capture_cursor_session_v1_iface = {
    "ext_image_copy_capture_cursor_session_v1", 1,
    2, cur_sess_requests,
    4, cur_sess_events,
};

static const struct wl_interface *copy_mgr_sess_types[3] = {
    NULL,
    &ext_image_capture_source_v1_iface,
    NULL,
};
static const struct wl_interface *copy_mgr_cur_types[3] = {
    &ext_image_copy_capture_cursor_session_v1_iface,
    &ext_image_capture_source_v1_iface,
    NULL, /* patched to c_wl_pointer_iface */
};
static const struct wl_message copy_mgr_requests[] = {
    { "create_session", "nou", copy_mgr_sess_types },
    { "create_pointer_cursor_session", "noo", copy_mgr_cur_types },
    { "destroy", "", c_null_types },
};
static const struct wl_interface ext_image_copy_capture_manager_v1_iface = {
    "ext_image_copy_capture_manager_v1", 1,
    3, copy_mgr_requests,
    0, NULL,
};

#define MAX_OUTPUTS 16

struct out_entry {
    int used;
    uint32_t global_name;
    uint32_t version;
    struct wl_proxy *wl_out;
    struct wl_proxy *src;
    struct wl_proxy *sess;
    char name[64];
    int32_t out_x, out_y;
    int32_t transform;
    int32_t buf_w, buf_h;
    int32_t scale;
    int has_session;
    int entered;
};

struct wl_cursor_state {
    struct wl_display *dpy;
    struct wl_proxy *registry;
    struct wl_proxy *seat;
    struct wl_proxy *pointer;
    struct wl_proxy *src_mgr;
    struct wl_proxy *copy_mgr;
    struct out_entry outs[MAX_OUTPUTS];
};

static pthread_mutex_t c_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_t c_thread;
static int c_running = 0;
static int c_debug = 0;
static int c_wake_pipe[2] = { -1, -1 };

static _Atomic int c_active = 0;
static _Atomic int c_has_pos = 0;
static _Atomic uint64_t c_seq = 0;

static pthread_mutex_t c_pos_mu = PTHREAD_MUTEX_INITIALIZER;
static char c_out_name[64];
static int32_t c_raw_x = 0;
static int32_t c_raw_y = 0;
static int32_t c_buf_w = 0;
static int32_t c_buf_h = 0;
static int32_t c_transform = 0;
static int32_t c_out_x = 0;
static int32_t c_out_y = 0;
static int32_t c_scale = 1;

static void destroy_out_session(struct out_entry *e) {
    if (e->sess) {
        union wl_argument empty[1];
        memset(empty, 0, sizeof(empty));
        c_proxy_marshal_array_flags(e->sess, 0 /* destroy */, NULL, 1, 1 /* WL_MARSHAL_FLAG_DESTROY */, empty);
        e->sess = NULL;
    }
    if (e->src) {
        union wl_argument empty[1];
        memset(empty, 0, sizeof(empty));
        c_proxy_marshal_array_flags(e->src, 0 /* destroy */, NULL, 1, 1 /* WL_MARSHAL_FLAG_DESTROY */, empty);
        e->src = NULL;
    }
    e->has_session = 0;
    e->entered = 0;
}

static void destroy_out_entry(struct out_entry *e) {
    destroy_out_session(e);
    if (e->wl_out) {
        if (e->version >= 3) {
            union wl_argument empty[1];
            memset(empty, 0, sizeof(empty));
            c_proxy_marshal_array_flags(e->wl_out, 0 /* release */, NULL, e->version, 1, empty);
        } else {
            c_proxy_destroy(e->wl_out);
        }
        e->wl_out = NULL;
    }
    memset(e, 0, sizeof(*e));
}

static void on_sess_enter(void *data, struct wl_proxy *proxy) {
    (void)proxy;
    struct out_entry *e = (struct out_entry *)data;
    e->entered = 1;
    if (c_debug) fprintf(stderr, "[wlcursor] enter output=%s\n", e->name);
}

static void on_sess_leave(void *data, struct wl_proxy *proxy) {
    (void)proxy;
    struct out_entry *e = (struct out_entry *)data;
    e->entered = 0;
    if (c_debug) fprintf(stderr, "[wlcursor] leave output=%s\n", e->name);
}

static void on_sess_position(void *data, struct wl_proxy *proxy, int32_t x, int32_t y) {
    (void)proxy;
    struct out_entry *e = (struct out_entry *)data;
    pthread_mutex_lock(&c_pos_mu);
    strncpy(c_out_name, e->name, sizeof(c_out_name) - 1);
    c_out_name[sizeof(c_out_name) - 1] = '\0';
    c_raw_x = x;
    c_raw_y = y;
    c_buf_w = e->buf_w;
    c_buf_h = e->buf_h;
    c_transform = e->transform;
    c_out_x = e->out_x;
    c_out_y = e->out_y;
    c_scale = e->scale > 0 ? e->scale : 1;
    pthread_mutex_unlock(&c_pos_mu);
    atomic_store(&c_has_pos, 1);
    uint64_t seq = atomic_fetch_add(&c_seq, 1) + 1;
    if (c_debug && (seq <= 5 || seq % 60 == 0)) {
        fprintf(stderr, "[wlcursor] pos seq=%llu out=%s raw=(%d,%d) buf=(%d,%d) tr=%d scale=%d\n",
                (unsigned long long)seq, e->name, x, y, e->buf_w, e->buf_h, e->transform, e->scale);
    }
}

static void on_sess_hotspot(void *data, struct wl_proxy *proxy, int32_t x, int32_t y) {
    (void)data; (void)proxy; (void)x; (void)y;
}

static void (*sess_listener[4])(void) = {
    (void (*)(void))on_sess_enter,
    (void (*)(void))on_sess_leave,
    (void (*)(void))on_sess_position,
    (void (*)(void))on_sess_hotspot,
};

static void ensure_sessions(struct wl_cursor_state *st) {
    if (!st->pointer || !st->src_mgr || !st->copy_mgr) return;
    int any = 0;
    for (int i = 0; i < MAX_OUTPUTS; i++) {
        struct out_entry *e = &st->outs[i];
        if (!e->used || !e->wl_out) continue;
        if (!e->has_session) {
            union wl_argument s_args[2];
            s_args[0].o = NULL;
            s_args[1].o = e->wl_out;
            e->src = c_proxy_marshal_array_flags(
                st->src_mgr, 0 /* create_source */, &ext_image_capture_source_v1_iface, 1, 0, s_args);
            if (!e->src) continue;

            union wl_argument c_args[3];
            c_args[0].o = NULL;
            c_args[1].o = e->src;
            c_args[2].o = st->pointer;
            e->sess = c_proxy_marshal_array_flags(
                st->copy_mgr, 1 /* create_pointer_cursor_session */,
                &ext_image_copy_capture_cursor_session_v1_iface, 1, 0, c_args);
            if (!e->sess) {
                destroy_out_session(e);
                continue;
            }
            c_proxy_add_listener(e->sess, sess_listener, e);
            e->has_session = 1;
            if (c_debug) fprintf(stderr, "[wlcursor] created cursor session for out=%s (global %u)\n", e->name, e->global_name);
        }
        if (e->has_session) any = 1;
    }
    if (any) {
        c_display_flush(st->dpy);
        atomic_store(&c_active, 1);
    }
}

/* No-op wl_pointer listener (v1 events 0..4) */
static void ptr_enter(void *d, struct wl_proxy *p, uint32_t s, struct wl_proxy *surf, int32_t x, int32_t y) {
    (void)d; (void)p; (void)s; (void)surf; (void)x; (void)y;
}
static void ptr_leave(void *d, struct wl_proxy *p, uint32_t s, struct wl_proxy *surf) {
    (void)d; (void)p; (void)s; (void)surf;
}
static void ptr_motion(void *d, struct wl_proxy *p, uint32_t t, int32_t x, int32_t y) {
    (void)d; (void)p; (void)t; (void)x; (void)y;
}
static void ptr_button(void *d, struct wl_proxy *p, uint32_t s, uint32_t t, uint32_t b, uint32_t st) {
    (void)d; (void)p; (void)s; (void)t; (void)b; (void)st;
}
static void ptr_axis(void *d, struct wl_proxy *p, uint32_t t, uint32_t a, int32_t v) {
    (void)d; (void)p; (void)t; (void)a; (void)v;
}

static void (*ptr_listener[5])(void) = {
    (void (*)(void))ptr_enter,
    (void (*)(void))ptr_leave,
    (void (*)(void))ptr_motion,
    (void (*)(void))ptr_button,
    (void (*)(void))ptr_axis,
};

static void on_seat_caps(void *data, struct wl_proxy *seat, uint32_t caps) {
    struct wl_cursor_state *st = (struct wl_cursor_state *)data;
    int has_ptr = (caps & 1u /* WL_SEAT_CAPABILITY_POINTER */) != 0;
    if (c_debug) fprintf(stderr, "[wlcursor] seat caps=0x%x has_ptr=%d\n", caps, has_ptr);
    if (has_ptr && !st->pointer) {
        union wl_argument args[1];
        args[0].o = NULL;
        st->pointer = c_proxy_marshal_array_flags(seat, 0 /* get_pointer */, c_wl_pointer_iface, 1, 0, args);
        if (st->pointer) {
            c_proxy_add_listener(st->pointer, ptr_listener, st);
            ensure_sessions(st);
        }
    } else if (!has_ptr && st->pointer) {
        for (int i = 0; i < MAX_OUTPUTS; i++) {
            if (st->outs[i].used) destroy_out_session(&st->outs[i]);
        }
        c_proxy_destroy(st->pointer);
        st->pointer = NULL;
        atomic_store(&c_active, 0);
    }
}

static void on_seat_name(void *data, struct wl_proxy *seat, const char *name) {
    (void)data; (void)seat; (void)name;
}

static void (*seat_listener[2])(void) = {
    (void (*)(void))on_seat_caps,
    (void (*)(void))on_seat_name,
};

static void on_out_geometry(
    void *data, struct wl_proxy *p,
    int32_t x, int32_t y, int32_t pw, int32_t ph,
    int32_t subpx, const char *make, const char *model, int32_t transform
) {
    (void)p; (void)pw; (void)ph; (void)subpx; (void)make; (void)model;
    struct out_entry *e = (struct out_entry *)data;
    e->out_x = x;
    e->out_y = y;
    e->transform = transform;
}

static void on_out_mode(void *data, struct wl_proxy *p, uint32_t flags, int32_t w, int32_t h, int32_t refresh) {
    (void)p; (void)refresh;
    struct out_entry *e = (struct out_entry *)data;
    if (flags & 1u /* WL_OUTPUT_MODE_CURRENT */) {
        e->buf_w = w;
        e->buf_h = h;
    }
}

static void on_out_done(void *data, struct wl_proxy *p) {
    (void)data; (void)p;
}

static void on_out_scale(void *data, struct wl_proxy *p, int32_t factor) {
    (void)p;
    struct out_entry *e = (struct out_entry *)data;
    e->scale = factor > 0 ? factor : 1;
}

static void on_out_name(void *data, struct wl_proxy *p, const char *name) {
    (void)p;
    struct out_entry *e = (struct out_entry *)data;
    if (name) {
        strncpy(e->name, name, sizeof(e->name) - 1);
        e->name[sizeof(e->name) - 1] = '\0';
    }
}

static void on_out_desc(void *data, struct wl_proxy *p, const char *desc) {
    (void)data; (void)p; (void)desc;
}

static void (*out_listener[6])(void) = {
    (void (*)(void))on_out_geometry,
    (void (*)(void))on_out_mode,
    (void (*)(void))on_out_done,
    (void (*)(void))on_out_scale,
    (void (*)(void))on_out_name,
    (void (*)(void))on_out_desc,
};

static void on_global(void *data, struct wl_proxy *reg, uint32_t name, const char *iface, uint32_t ver) {
    struct wl_cursor_state *st = (struct wl_cursor_state *)data;
    if (strcmp(iface, "wl_seat") == 0 && !st->seat) {
        union wl_argument args[4];
        args[0].u = name;
        args[1].s = c_wl_seat_iface->name;
        args[2].u = 1; /* bind v1 so wl_pointer only sends v1 events */
        args[3].o = NULL;
        st->seat = c_proxy_marshal_array_flags(reg, 0 /* bind */, c_wl_seat_iface, 1, 0, args);
        if (st->seat) c_proxy_add_listener(st->seat, seat_listener, st);
    } else if (strcmp(iface, "wl_output") == 0) {
        int slot = -1;
        for (int i = 0; i < MAX_OUTPUTS; i++) {
            if (!st->outs[i].used) { slot = i; break; }
        }
        if (slot >= 0) {
            uint32_t bind_ver = ver >= 4 ? 4 : ver;
            if (bind_ver < 1) bind_ver = 1;
            struct out_entry *e = &st->outs[slot];
            memset(e, 0, sizeof(*e));
            e->used = 1;
            e->global_name = name;
            e->version = bind_ver;
            e->scale = 1;
            union wl_argument args[4];
            args[0].u = name;
            args[1].s = c_wl_output_iface->name;
            args[2].u = bind_ver;
            args[3].o = NULL;
            e->wl_out = c_proxy_marshal_array_flags(reg, 0 /* bind */, c_wl_output_iface, bind_ver, 0, args);
            if (e->wl_out) {
                c_proxy_add_listener(e->wl_out, out_listener, e);
                ensure_sessions(st);
            } else {
                e->used = 0;
            }
        }
    } else if (strcmp(iface, "ext_output_image_capture_source_manager_v1") == 0 && !st->src_mgr) {
        union wl_argument args[4];
        args[0].u = name;
        args[1].s = ext_output_image_capture_source_manager_v1_iface.name;
        args[2].u = 1;
        args[3].o = NULL;
        st->src_mgr = c_proxy_marshal_array_flags(
            reg, 0 /* bind */, &ext_output_image_capture_source_manager_v1_iface, 1, 0, args);
        ensure_sessions(st);
    } else if (strcmp(iface, "ext_image_copy_capture_manager_v1") == 0 && !st->copy_mgr) {
        union wl_argument args[4];
        args[0].u = name;
        args[1].s = ext_image_copy_capture_manager_v1_iface.name;
        args[2].u = 1;
        args[3].o = NULL;
        st->copy_mgr = c_proxy_marshal_array_flags(
            reg, 0 /* bind */, &ext_image_copy_capture_manager_v1_iface, 1, 0, args);
        ensure_sessions(st);
    }
}

static void on_global_remove(void *data, struct wl_proxy *reg, uint32_t name) {
    (void)reg;
    struct wl_cursor_state *st = (struct wl_cursor_state *)data;
    for (int i = 0; i < MAX_OUTPUTS; i++) {
        if (st->outs[i].used && st->outs[i].global_name == name) {
            destroy_out_entry(&st->outs[i]);
        }
    }
}

static void (*reg_listener[2])(void) = {
    (void (*)(void))on_global,
    (void (*)(void))on_global_remove,
};

static int load_cursor_wl_syms(void) {
    if (c_wl_lib) return 1;
    c_wl_lib = dlopen("libwayland-client.so.0", RTLD_LAZY | RTLD_LOCAL);
    if (!c_wl_lib) return 0;
    c_display_connect = (fn_display_connect)dlsym(c_wl_lib, "wl_display_connect");
    c_display_disconnect = (fn_display_disconnect)dlsym(c_wl_lib, "wl_display_disconnect");
    c_display_roundtrip = (fn_display_roundtrip)dlsym(c_wl_lib, "wl_display_roundtrip");
    c_display_dispatch = (fn_display_dispatch)dlsym(c_wl_lib, "wl_display_dispatch");
    c_display_dispatch_pending = (fn_display_dispatch_pending)dlsym(c_wl_lib, "wl_display_dispatch_pending");
    c_display_flush = (fn_display_flush)dlsym(c_wl_lib, "wl_display_flush");
    c_display_get_fd = (fn_display_get_fd)dlsym(c_wl_lib, "wl_display_get_fd");
    c_proxy_add_listener = (fn_proxy_add_listener)dlsym(c_wl_lib, "wl_proxy_add_listener");
    c_proxy_destroy = (fn_proxy_destroy)dlsym(c_wl_lib, "wl_proxy_destroy");
    c_proxy_marshal_array_flags = (fn_proxy_marshal_array_flags)dlsym(c_wl_lib, "wl_proxy_marshal_array_flags");
    c_wl_registry_iface = (const struct wl_interface *)dlsym(c_wl_lib, "wl_registry_interface");
    c_wl_seat_iface = (const struct wl_interface *)dlsym(c_wl_lib, "wl_seat_interface");
    c_wl_pointer_iface = (const struct wl_interface *)dlsym(c_wl_lib, "wl_pointer_interface");
    c_wl_output_iface = (const struct wl_interface *)dlsym(c_wl_lib, "wl_output_interface");
    if (!c_display_connect || !c_display_disconnect || !c_display_roundtrip || !c_display_dispatch ||
        !c_display_dispatch_pending || !c_display_flush || !c_display_get_fd ||
        !c_proxy_add_listener || !c_proxy_destroy || !c_proxy_marshal_array_flags ||
        !c_wl_registry_iface || !c_wl_seat_iface || !c_wl_pointer_iface || !c_wl_output_iface) {
        dlclose(c_wl_lib);
        c_wl_lib = NULL;
        return 0;
    }
    src_mgr_create_types[1] = c_wl_output_iface;
    copy_mgr_cur_types[2] = c_wl_pointer_iface;
    return 1;
}

static void *wl_cursor_thread(void *arg) {
    (void)arg;
    struct wl_cursor_state st;
    memset(&st, 0, sizeof(st));

    st.dpy = c_display_connect(NULL);
    if (!st.dpy) {
        if (c_debug) fprintf(stderr, "[wlcursor] wl_display_connect failed\n");
        return NULL;
    }

    union wl_argument reg_args[1];
    reg_args[0].o = NULL;
    st.registry = c_proxy_marshal_array_flags(
        (struct wl_proxy *)st.dpy, 1 /* get_registry */, c_wl_registry_iface, 1, 0, reg_args);
    if (!st.registry) {
        c_display_disconnect(st.dpy);
        return NULL;
    }
    c_proxy_add_listener(st.registry, reg_listener, &st);
    int rt1 = c_display_roundtrip(st.dpy); /* globals */
    int rt2 = c_display_roundtrip(st.dpy); /* seat caps + output info */
    ensure_sessions(&st);
    if (c_debug) {
        fprintf(stderr, "[wlcursor] roundtrip=(%d,%d) seat=%p ptr=%p src_mgr=%p copy_mgr=%p active=%d\n",
                rt1, rt2, (void *)st.seat, (void *)st.pointer,
                (void *)st.src_mgr, (void *)st.copy_mgr, atomic_load(&c_active));
    }

    if (st.src_mgr && st.copy_mgr && st.seat) {
        int wl_fd = c_display_get_fd(st.dpy);
        struct pollfd fds[2];
        fds[0].fd = wl_fd;
        fds[0].events = POLLIN;
        fds[1].fd = c_wake_pipe[0];
        fds[1].events = POLLIN;

        while (1) {
            c_display_dispatch_pending(st.dpy);
            if (c_display_flush(st.dpy) < 0) {
                if (c_debug) fprintf(stderr, "[wlcursor] wl_display_flush failed\n");
                break;
            }
            int rc = poll(fds, 2, -1);
            if (rc < 0) break;
            if (fds[1].revents & (POLLIN | POLLHUP | POLLERR)) break;
            if (fds[0].revents & (POLLHUP | POLLERR)) {
                if (c_debug) fprintf(stderr, "[wlcursor] wl_fd hangup/error revents=0x%x\n", fds[0].revents);
                break;
            }
            if (fds[0].revents & POLLIN) {
                if (c_display_dispatch(st.dpy) < 0) {
                    if (c_debug) fprintf(stderr, "[wlcursor] wl_display_dispatch failed\n");
                    break;
                }
            }
        }
    }

    atomic_store(&c_active, 0);
    for (int i = 0; i < MAX_OUTPUTS; i++) {
        if (st.outs[i].used) destroy_out_entry(&st.outs[i]);
    }
    if (st.copy_mgr) {
        union wl_argument empty[1];
        memset(empty, 0, sizeof(empty));
        c_proxy_marshal_array_flags(st.copy_mgr, 2 /* destroy */, NULL, 1, 1, empty);
    }
    if (st.src_mgr) {
        union wl_argument empty[1];
        memset(empty, 0, sizeof(empty));
        c_proxy_marshal_array_flags(st.src_mgr, 1 /* destroy */, NULL, 1, 1, empty);
    }
    if (st.pointer) c_proxy_destroy(st.pointer);
    if (st.seat) c_proxy_destroy(st.seat);
    if (st.registry) c_proxy_destroy(st.registry);
    c_display_disconnect(st.dpy);
    return NULL;
}

int wl_cursor_start(void) {
    pthread_mutex_lock(&c_mu);
    if (c_running) {
        pthread_mutex_unlock(&c_mu);
        return atomic_load(&c_active);
    }
    const char *dbg = getenv("CATCURSOR_DEBUG");
    c_debug = (dbg && dbg[0] == '1');
    if (!load_cursor_wl_syms()) {
        if (c_debug) fprintf(stderr, "[wlcursor] load_cursor_wl_syms failed\n");
        pthread_mutex_unlock(&c_mu);
        return 0;
    }
    if (pipe(c_wake_pipe) != 0) {
        pthread_mutex_unlock(&c_mu);
        return 0;
    }
    atomic_store(&c_active, 0);
    atomic_store(&c_has_pos, 0);
    atomic_store(&c_seq, 0);
    pthread_mutex_lock(&c_pos_mu);
    c_out_name[0] = '\0';
    pthread_mutex_unlock(&c_pos_mu);
    if (pthread_create(&c_thread, NULL, wl_cursor_thread, NULL) == 0) {
        c_running = 1;
    } else {
        close(c_wake_pipe[0]);
        close(c_wake_pipe[1]);
        c_wake_pipe[0] = c_wake_pipe[1] = -1;
    }
    pthread_mutex_unlock(&c_mu);
    return c_running;
}

int wl_cursor_is_active(void) {
    return atomic_load(&c_active);
}

int wl_cursor_has_pos(void) {
    return atomic_load(&c_has_pos);
}

uint64_t wl_cursor_poll(
    char *out_name, int out_name_cap,
    int32_t *raw_x, int32_t *raw_y,
    int32_t *buf_w, int32_t *buf_h,
    int32_t *transform,
    int32_t *out_x, int32_t *out_y,
    int32_t *scale
) {
    uint64_t seq = atomic_load(&c_seq);
    if (seq == 0) return 0;
    pthread_mutex_lock(&c_pos_mu);
    if (out_name && out_name_cap > 0) {
        strncpy(out_name, c_out_name, (size_t)out_name_cap - 1);
        out_name[out_name_cap - 1] = '\0';
    }
    if (raw_x) *raw_x = c_raw_x;
    if (raw_y) *raw_y = c_raw_y;
    if (buf_w) *buf_w = c_buf_w;
    if (buf_h) *buf_h = c_buf_h;
    if (transform) *transform = c_transform;
    if (out_x) *out_x = c_out_x;
    if (out_y) *out_y = c_out_y;
    if (scale) *scale = c_scale;
    pthread_mutex_unlock(&c_pos_mu);
    return seq;
}

void wl_cursor_stop(void) {
    pthread_mutex_lock(&c_mu);
    if (c_running) {
        if (c_wake_pipe[1] >= 0) {
            char b = 1;
            ssize_t _w = write(c_wake_pipe[1], &b, 1);
            (void)_w;
        }
        pthread_join(c_thread, NULL);
        if (c_wake_pipe[0] >= 0) close(c_wake_pipe[0]);
        if (c_wake_pipe[1] >= 0) close(c_wake_pipe[1]);
        c_wake_pipe[0] = c_wake_pipe[1] = -1;
        c_running = 0;
        atomic_store(&c_active, 0);
        atomic_store(&c_has_pos, 0);
    }
    pthread_mutex_unlock(&c_mu);
}
