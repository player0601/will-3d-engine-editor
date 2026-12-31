#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif

#define VERSION 8

typedef struct {
    int32_t x, y, w, h, pad, page, smooth, map;
    int32_t piece, corner0, corner1, own0, own1, obj;
    double n[3], o[3], e1[3], e2[3], s0, s1, t0, t1;
} Chart;

typedef struct {
    int32_t tri0, ntri, cells, bucket0, has_n, has_tn;
} Map;

typedef struct {
    double st[6];
    double p[9];
    double fn[3];
    double n[9];
} MapTri;

typedef struct {
    double a[3], col[3], near_, far_;
    int32_t dir, cast;
    const uint8_t *skip;
} Light;

typedef struct {
    int32_t ntri, dim[3];
    double lo[3], cell;
    double *tri;
    int32_t *start, *item;
} Grid;

typedef struct {
    const Grid *grid;
    const Chart *charts;
    const Map *maps;
    const MapTri *mtris;
    const int32_t *bstart, *bitem;
    const int32_t *pieces;
    const double *corners;
    const double *own;
    const Light *lights;
    int32_t nlights, size, soften, shadows;
    double amb[3], keep, scale, gap, spread, own_gap;
    uint8_t **pages;
} Scene;

typedef struct {
    int32_t *seen;
    int32_t ray;
} Scratch;

static double dot(const double *a, const double *b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
static double len(const double *v) { return sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]); }

static void normalize(const double *v, double *out) {
    double l = len(v);
    if (l < 1e-12) { out[0] = out[1] = out[2] = 0.0; return; }
    out[0] = v[0] / l; out[1] = v[1] / l; out[2] = v[2] / l;
}

API int32_t wb_version(void) { return VERSION; }

static int32_t cellof(const Grid *g, double v, int k) { return (int32_t)floor((v - g->lo[k]) / g->cell); }

API void wb_grid_free(Grid *g) {
    if (!g) return;
    free(g->tri); free(g->start); free(g->item); free(g);
}

API Grid *wb_grid_new(const double *tris, int32_t n, int32_t target) {
    Grid *g = (Grid *)calloc(1, sizeof(Grid));
    if (!g) return 0;
    g->ntri = n; g->cell = 1.0;
    if (n <= 0) return g;
    double lo[3] = {INFINITY, INFINITY, INFINITY}, hi[3] = {-INFINITY, -INFINITY, -INFINITY};
    for (int64_t i = 0; i < (int64_t)n * 3; i++)
        for (int k = 0; k < 3; k++) {
            double v = tris[i * 3 + k];
            if (v < lo[k]) lo[k] = v;
            if (v > hi[k]) hi[k] = v;
        }
    double ext = 0.0;
    for (int k = 0; k < 3; k++) { g->lo[k] = lo[k]; if (hi[k] - lo[k] > ext) ext = hi[k] - lo[k]; }
    if (ext == 0.0) ext = 1.0;
    g->cell = ext / (double)target;
    if (g->cell <= 0) g->cell = 1.0;
    for (int k = 0; k < 3; k++) g->dim[k] = cellof(g, hi[k], k) + 1;
    int64_t cells = (int64_t)g->dim[0] * g->dim[1] * g->dim[2];
    g->tri = (double *)malloc(sizeof(double) * 9 * (size_t)n);
    g->start = (int32_t *)calloc((size_t)cells + 2, sizeof(int32_t));
    if (!g->tri || !g->start) { wb_grid_free(g); return 0; }
    for (int32_t t = 0; t < n; t++) {
        const double *a = tris + (int64_t)t * 9;
        double *d = g->tri + (int64_t)t * 9;
        for (int k = 0; k < 3; k++) { d[k] = a[k]; d[3 + k] = a[3 + k] - a[k]; d[6 + k] = a[6 + k] - a[k]; }
    }
    for (int pass = 0; pass < 2; pass++) {
        for (int32_t t = 0; t < n; t++) {
            const double *a = tris + (int64_t)t * 9;
            int32_t i0[3], i1[3];
            for (int k = 0; k < 3; k++) {
                double mn = fmin(a[k], fmin(a[3 + k], a[6 + k])), mx = fmax(a[k], fmax(a[3 + k], a[6 + k]));
                i0[k] = cellof(g, mn, k); i1[k] = cellof(g, mx, k);
            }
            for (int32_t x = i0[0]; x <= i1[0]; x++)
                for (int32_t y = i0[1]; y <= i1[1]; y++)
                    for (int32_t z = i0[2]; z <= i1[2]; z++) {
                        int64_t c = ((int64_t)x * g->dim[1] + y) * g->dim[2] + z;
                        if (pass == 0) g->start[c + 2]++;
                        else g->item[g->start[c + 1]++] = t;
                    }
        }
        if (pass == 0) {
            int64_t sum = 0;
            for (int64_t c = 0; c < cells + 2; c++) {
                sum += g->start[c];
                if (sum > 0x7FFFFFF0) { wb_grid_free(g); return 0; }
                g->start[c] = (int32_t)sum;
            }
            g->item = (int32_t *)malloc(sizeof(int32_t) * (size_t)(sum > 0 ? sum : 1));
            if (!g->item) { wb_grid_free(g); return 0; }
        }
    }
    return g;
}

static int hits(const double *o, const double *d, double mint, double maxt, const double *t) {
    const double *e1 = t + 3, *e2 = t + 6;
    double px = d[1] * e2[2] - d[2] * e2[1], py = d[2] * e2[0] - d[0] * e2[2], pz = d[0] * e2[1] - d[1] * e2[0];
    double det = e1[0] * px + e1[1] * py + e1[2] * pz;
    if (-1e-9 < det && det < 1e-9) return 0;
    double inv = 1.0 / det;
    double tx = o[0] - t[0], ty = o[1] - t[1], tz = o[2] - t[2];
    double u = (tx * px + ty * py + tz * pz) * inv;
    if (u < 0.0 || u > 1.0) return 0;
    double qx = ty * e1[2] - tz * e1[1], qy = tz * e1[0] - tx * e1[2], qz = tx * e1[1] - ty * e1[0];
    double v = (d[0] * qx + d[1] * qy + d[2] * qz) * inv;
    if (v < 0.0 || u + v > 1.0) return 0;
    double r = (e2[0] * qx + e2[1] * qy + e2[2] * qz) * inv;
    return mint < r && r < maxt;
}

static int blocked(const Grid *g, const double *o, const double *d, double mint, double maxt, Scratch *s, int32_t *last, const int32_t *pieces, int32_t miss, double near_own) {
    if (g->ntri <= 0) return 0;
    if (last && *last >= 0 && hits(o, d, pieces && pieces[*last] == miss ? near_own : mint, maxt, g->tri + (int64_t)*last * 9)) return 1;
    int32_t idx[3], step[3] = {0, 0, 0};
    double tmax[3] = {1e30, 1e30, 1e30}, tdelta[3] = {1e30, 1e30, 1e30};
    for (int k = 0; k < 3; k++) {
        idx[k] = cellof(g, o[k], k);
        if (d[k] > 1e-12) {
            step[k] = 1;
            tmax[k] = (g->lo[k] + (idx[k] + 1) * g->cell - o[k]) / d[k];
            tdelta[k] = g->cell / d[k];
        } else if (d[k] < -1e-12) {
            step[k] = -1;
            tmax[k] = (g->lo[k] + idx[k] * g->cell - o[k]) / d[k];
            tdelta[k] = -g->cell / d[k];
        }
    }
    if (++s->ray == 0x7FFFFFFF) { memset(s->seen, 0, sizeof(int32_t) * (size_t)g->ntri); s->ray = 1; }
    for (int guard = 0; guard < 65536; guard++) {
        if (idx[0] >= 0 && idx[1] >= 0 && idx[2] >= 0 && idx[0] < g->dim[0] && idx[1] < g->dim[1] && idx[2] < g->dim[2]) {
            int64_t c = ((int64_t)idx[0] * g->dim[1] + idx[1]) * g->dim[2] + idx[2];
            for (int32_t i = g->start[c], e = g->start[c + 1]; i < e; i++) {
                int32_t t = g->item[i];
                if (s->seen[t] == s->ray) continue;
                s->seen[t] = s->ray;
                if (hits(o, d, pieces && pieces[t] == miss ? near_own : mint, maxt, g->tri + (int64_t)t * 9)) { if (last) *last = t; return 1; }
            }
        }
        int k = (tmax[0] <= tmax[1] && tmax[0] <= tmax[2]) ? 0 : (tmax[1] <= tmax[2] ? 1 : 2);
        if (tmax[k] > maxt || step[k] == 0) return 0;
        idx[k] += step[k];
        if (step[k] > 0 ? idx[k] >= g->dim[k] : idx[k] < 0) return 0;
        tmax[k] += tdelta[k];
    }
    return 0;
}

static int bary(double px, double py, const double *t, double *w) {
    double v0x = t[4] - t[0], v0y = t[5] - t[1], v1x = t[2] - t[0], v1y = t[3] - t[1], v2x = px - t[0], v2y = py - t[1];
    double d00 = v0x * v0x + v0y * v0y, d01 = v0x * v1x + v0y * v1y, d11 = v1x * v1x + v1y * v1y;
    double d20 = v2x * v0x + v2y * v0y, d21 = v2x * v1x + v2y * v1y;
    double den = d00 * d11 - d01 * d01;
    if (fabs(den) < 1e-12) return 0;
    double u = (d11 * d20 - d01 * d21) / den, v = (d00 * d21 - d01 * d20) / den;
    w[0] = 1.0 - u - v; w[1] = v; w[2] = u;
    return 1;
}

static const MapTri *locate(const Scene *s, const Chart *c, double fs, double ft, double *w) {
    if (c->map < 0) return 0;
    const Map *m = s->maps + c->map;
    double fx = fs * m->cells, fy = ft * m->cells;
    int32_t x = (int32_t)fx, y = (int32_t)fy;
    if (x < 0 || y < 0 || x >= m->cells || y >= m->cells) return 0;
    const int32_t *b = s->bstart + m->bucket0 + y * m->cells + x;
    const MapTri *best = 0;
    double err = 0.0, q[3];
    for (int32_t i = b[0]; i < b[1]; i++) {
        const MapTri *t = s->mtris + m->tri0 + s->bitem[i];
        if (!bary(fs, ft, t->st, q)) continue;
        if (q[0] >= -1e-6 && q[1] >= -1e-6 && q[2] >= -1e-6) { memcpy(w, q, sizeof(q)); return t; }
        double lo = q[0] < q[1] ? q[0] : q[1];
        if (q[2] < lo) lo = q[2];
        if (!best || -lo < err) { best = t; err = -lo; memcpy(w, q, sizeof(q)); }
    }
    return best && err < 0.25 ? best : 0;
}

static void world_at(const Chart *c, const MapTri *t, const double *w, double fs, double ft, double *out) {
    if (t) {
        for (int k = 0; k < 3; k++) out[k] = w[0] * t->p[k] + w[1] * t->p[3 + k] + w[2] * t->p[6 + k];
        return;
    }
    double s = c->s0 + fs * (c->s1 - c->s0), r = c->t0 + ft * (c->t1 - c->t0);
    for (int k = 0; k < 3; k++) out[k] = c->o[k] + c->e1[k] * s + c->e2[k] * r;
}

static double fsum4(const double *v, int n) {
    double sum = 0.0, c = 0.0;
    for (int i = 0; i < n; i++) {
        double t = sum + v[i];
        c += fabs(sum) >= fabs(v[i]) ? (sum - t) + v[i] : (v[i] - t) + sum;
        sum = t;
    }
    return sum + c;
}

static void normal_at(const Scene *s, const Chart *c, const MapTri *t, const double *w, double fs, double ft, double *out) {
    double v[3];
    if (t) {
        const Map *m = s->maps + c->map;
        memcpy(out, t->fn, sizeof(v));
        if (!m->has_n) return;
        for (int k = 0; k < 3; k++) v[k] = w[0] * t->n[k] + w[1] * t->n[3 + k] + w[2] * t->n[6 + k];
        normalize(v, v);
        if (len(v) > 1e-9) memcpy(out, v, sizeof(v));
        return;
    }
    memcpy(out, c->n, sizeof(v));
    int n = c->corner1 - c->corner0;
    if (n < 3) return;
    const double *q = s->corners + (int64_t)c->corner0 * 5;
    double b[3], cw[4] = {0, 0, 0, 0};
    int ok = 0;
    if (n == 4) {
        int slot[4] = {-1, -1, -1, -1};
        for (int i = 0; i < 4; i++) slot[(q[i * 5 + 3] > 0.5 ? 1 : 0) + (q[i * 5 + 4] > 0.5 ? 2 : 0)] = i;
        if (slot[0] >= 0 && slot[1] >= 0 && slot[2] >= 0 && slot[3] >= 0) {
            cw[slot[0]] = (1 - fs) * (1 - ft);
            cw[slot[1]] = fs * (1 - ft);
            cw[slot[3]] = fs * ft;
            cw[slot[2]] = (1 - fs) * ft;
            ok = 1;
        }
    }
    if (!ok) {
        double st[6] = {q[3], q[4], q[8], q[9], q[13], q[14]};
        if (!bary(fs, ft, st, b)) return;
        cw[0] = b[0]; cw[1] = b[1]; cw[2] = b[2];
        n = 3;
    }
    for (int k = 0; k < 3; k++) {
        double p[4];
        for (int i = 0; i < n; i++) p[i] = cw[i] * q[i * 5 + k];
        v[k] = fsum4(p, n);
    }
    normalize(v, v);
    if (len(v) > 1e-9) memcpy(out, v, sizeof(v));
}

static double shadow_lift(const Scene *s, const Chart *c, const MapTri *t, const double *w, const double *wp, const double *n) {
    if (!t || !s->maps[c->map].has_tn) return 0.0;
    double q[3] = {0, 0, 0};
    for (int i = 0; i < 3; i++) {
        const double *pv = t->p + i * 3, *nv = t->n + i * 3;
        double d = (wp[0] - pv[0]) * nv[0] + (wp[1] - pv[1]) * nv[1] + (wp[2] - pv[2]) * nv[2];
        for (int k = 0; k < 3; k++) q[k] += w[i] * (wp[k] - d * nv[k]);
    }
    double lift = (q[0] - wp[0]) * n[0] + (q[1] - wp[1]) * n[1] + (q[2] - wp[2]) * n[2];
    return lift > 0.0 ? lift : 0.0;
}

static int faces_light(const Scene *s, const Chart *c, const double *lp) {
    if (c->map < 0) return 1;
    const Map *m = s->maps + c->map;
    for (int32_t i = 0; i < m->ntri; i++) {
        const MapTri *t = s->mtris + m->tri0 + i;
        for (int j = 0; j < 3; j++) {
            const double *p = t->p + j * 3, *n = m->has_n ? t->n + j * 3 : t->fn;
            if ((lp[0] - p[0]) * n[0] + (lp[1] - p[1]) * n[1] + (lp[2] - p[2]) * n[2] > 0.0) return 1;
        }
    }
    return 0;
}

static void closest(const double *p, const double *t, double *q) {
    const double *ab = t + 3, *ac = t + 6;
    double ap[3] = {p[0] - t[0], p[1] - t[1], p[2] - t[2]}, v, w;
    double d1 = dot(ab, ap), d2 = dot(ac, ap);
    double bp[3] = {ap[0] - ab[0], ap[1] - ab[1], ap[2] - ab[2]}, cp[3] = {ap[0] - ac[0], ap[1] - ac[1], ap[2] - ac[2]};
    double d3 = dot(ab, bp), d4 = dot(ac, bp), d5 = dot(ab, cp), d6 = dot(ac, cp);
    double vc = d1 * d4 - d3 * d2, vb = d5 * d2 - d1 * d6, va = d3 * d6 - d5 * d4;
    if (d1 <= 0.0 && d2 <= 0.0) { v = 0.0; w = 0.0; }
    else if (d3 >= 0.0 && d4 <= d3) { v = 1.0; w = 0.0; }
    else if (d6 >= 0.0 && d5 <= d6) { v = 0.0; w = 1.0; }
    else if (vc <= 0.0 && d1 >= 0.0 && d3 <= 0.0) { v = d1 / (d1 - d3); w = 0.0; }
    else if (vb <= 0.0 && d2 >= 0.0 && d6 <= 0.0) { v = 0.0; w = d2 / (d2 - d6); }
    else if (va <= 0.0 && d4 - d3 >= 0.0 && d5 - d6 >= 0.0) { w = (d4 - d3) / ((d4 - d3) + (d5 - d6)); v = 1.0 - w; }
    else { double s = va + vb + vc; v = vb / s; w = vc / s; }
    for (int k = 0; k < 3; k++) q[k] = t[k] + ab[k] * v + ac[k] * w;
}

static void onto_chart(const Scene *s, const Chart *c, const double *p, double *out) {
    double best = INFINITY, q[3];
    const double *hit = 0;
    memcpy(out, p, sizeof(q));
    for (int32_t i = c->own0; i < c->own1; i++) {
        const double *t = s->own + (int64_t)i * 9;
        closest(p, t, q);
        double d[3] = {q[0] - p[0], q[1] - p[1], q[2] - p[2]}, l = dot(d, d);
        if (l < best) { best = l; hit = t; memcpy(out, q, sizeof(q)); if (l < 1e-6) break; }
    }
    if (!hit || best < 1e-6) { memcpy(out, p, sizeof(q)); return; }
    double in[3];
    for (int k = 0; k < 3; k++) in[k] = hit[k] + (hit[3 + k] + hit[6 + k]) / 3.0 - out[k];
    double l = len(in);
    if (l > 1e-9) { double f = 0.1 / l; if (f > 0.5) f = 0.5; for (int k = 0; k < 3; k++) out[k] += in[k] * f; }
}

static const MapTri *nearest(const Scene *s, const Chart *c, double fs, double ft, double *w) {
    const Map *m = s->maps + c->map;
    double sx = c->s1 - c->s0, sy = c->t1 - c->t0, best = INFINITY, x = fs * sx, y = ft * sy;
    const MapTri *hit = 0;
    for (int32_t i = 0; i < m->ntri; i++) {
        const MapTri *t = s->mtris + m->tri0 + i;
        for (int k = 0; k < 3; k++) {
            int j = (k + 1) % 3;
            double ax = t->st[k * 2] * sx, ay = t->st[k * 2 + 1] * sy, bx = t->st[j * 2] * sx - ax, by = t->st[j * 2 + 1] * sy - ay;
            double l = bx * bx + by * by, u = l > 1e-18 ? ((x - ax) * bx + (y - ay) * by) / l : 0.0;
            u = u < 0.0 ? 0.0 : u > 1.0 ? 1.0 : u;
            double dx = ax + bx * u - x, dy = ay + by * u - y, d = dx * dx + dy * dy;
            if (d < best) { best = d; hit = t; w[0] = w[1] = w[2] = 0.0; w[k] = 1.0 - u; w[j] = u; }
        }
    }
    return hit;
}

static const int8_t AROUND[8][2] = {{-1, -1}, {1, -1}, {1, 1}, {-1, 1}, {0, -1}, {1, 0}, {0, 1}, {-1, 0}};

static void around(const Scene *s, const Chart *c, Scratch *z, const double *n, const double *o, double tw, double th, double (*out)[3]) {
    double u[3], v[3], q = dot(c->e1, n);
    for (int k = 0; k < 3; k++) u[k] = c->e1[k] - n[k] * q;
    normalize(u, u);
    v[0] = n[1] * u[2] - n[2] * u[1]; v[1] = n[2] * u[0] - n[0] * u[2]; v[2] = n[0] * u[1] - n[1] * u[0];
    for (int i = 0; i < 8; i++) {
        double d[3], a = AROUND[i][0] * tw * s->spread, b = AROUND[i][1] * th * s->spread;
        for (int k = 0; k < 3; k++) d[k] = u[k] * a + v[k] * b;
        double l = len(d);
        memcpy(out[i], o, sizeof(double) * 3);
        if (l < 1e-9) continue;
        for (int k = 0; k < 3; k++) d[k] /= l;
        if (blocked(s->grid, o, d, 1e-4, l * 1.05, z, 0, 0, 0, 0.0)) continue;
        for (int k = 0; k < 3; k++) out[i][k] += d[k] * l;
    }
}

static uint8_t byte_of(double v) { return v >= 1.0 ? 255 : v <= 0.0 ? 0 : (uint8_t)(int)(v * 255.0 + 0.5); }

static int soften(uint8_t *atlas, int size, const Chart *c, int cw) {
    int w = c->w, h = c->h, tw = cw + 8;
    uint8_t *src = (uint8_t *)malloc((size_t)w * h * 3);
    if (!src) return 0;
    for (int j = 0; j < h; j++) {
        const uint8_t *a = atlas + ((int64_t)(c->y + j) * size + c->x) * 4;
        for (int i = 0; i < w; i++) memcpy(src + ((int64_t)j * w + i) * 3, a + i * 4, 3);
    }
    for (int j = 0; j < h; j++) {
        const uint8_t *r0 = src + (int64_t)(j > 0 ? j - 1 : 0) * w * 3, *r1 = src + (int64_t)j * w * 3;
        const uint8_t *r2 = src + (int64_t)(j < h - 1 ? j + 1 : h - 1) * w * 3;
        uint8_t *a = atlas + ((int64_t)(c->y + j) * size + c->x) * 4;
        for (int i = 0; i < w; i++) {
            int l = (i > 0 ? i - 1 : 0) * 3, m = i * 3, r = (i < w - 1 ? i + 1 : w - 1) * 3;
            for (int k = 0; k < 3; k++) {
                int tot = r0[l + k] + r0[m + k] + r0[r + k] + r1[l + k] + r1[m + k] * cw + r1[r + k] + r2[l + k] + r2[m + k] + r2[r + k];
                a[i * 4 + k] = (uint8_t)((tot + tw / 2) / tw);
            }
        }
    }
    free(src);
    return 1;
}

API Scratch *wb_scratch_new(int32_t ntri) {
    Scratch *s = (Scratch *)calloc(1, sizeof(Scratch));
    if (!s) return 0;
    s->seen = (int32_t *)calloc((size_t)ntri + 1, sizeof(int32_t));
    if (!s->seen) { free(s); return 0; }
    return s;
}

API void wb_scratch_free(Scratch *s) {
    if (!s) return;
    free(s->seen); free(s);
}

typedef struct { const Light *l; int32_t cast, last; } Lit;

API int64_t wb_light(const Scene *s, Scratch *z, int32_t ci, int32_t row0, int32_t row1) {
    const Chart *c = s->charts + ci;
    int iw = c->w - 2 * c->pad, ih = c->h - 2 * c->pad;
    int64_t rays = 0;
    if (iw <= 0 || ih <= 0) return 0;
    Lit *lit = (Lit *)malloc(sizeof(Lit) * (size_t)(s->nlights + 1));
    if (!lit) return -1;
    double w[3] = {0, 0, 0}, lo[3] = {INFINITY, INFINITY, INFINITY}, hi[3] = {-INFINITY, -INFINITY, -INFINITY};
    for (int32_t i = c->own0; i < c->own1; i++) {
        const double *t = s->own + (int64_t)i * 9;
        for (int k = 0; k < 3; k++) {
            lo[k] = fmin(lo[k], t[k] + fmin(0.0, fmin(t[3 + k], t[6 + k])));
            hi[k] = fmax(hi[k], t[k] + fmax(0.0, fmax(t[3 + k], t[6 + k])));
        }
    }
    double cd = dot(c->n, c->o);
    double base[3] = {s->amb[0], s->amb[1], s->amb[2]};
    int nl = 0;
    for (int32_t i = 0; i < s->nlights; i++) {
        const Light *l = s->lights + i;
        if (l->skip && l->skip[c->obj]) continue;
        if (l->dir == 2) { for (int k = 0; k < 3; k++) base[k] += l->col[k]; continue; }
        if (!l->dir) {
            double d2 = 0.0;
            for (int k = 0; k < 3; k++) {
                if (l->a[k] < lo[k]) d2 += (lo[k] - l->a[k]) * (lo[k] - l->a[k]);
                else if (l->a[k] > hi[k]) d2 += (l->a[k] - hi[k]) * (l->a[k] - hi[k]);
            }
            if (d2 >= l->far_ * l->far_) continue;
            if (c->smooth) { if (!faces_light(s, c, l->a)) continue; }
            else if (l->a[0] * c->n[0] + l->a[1] * c->n[1] + l->a[2] * c->n[2] - cd <= 0.0) continue;
        }
        lit[nl].l = l; lit[nl].cast = s->grid && s->shadows && l->cast; lit[nl].last = -1; nl++;
    }
    uint8_t *atlas = s->pages[c->page];
    for (int py = row0; py < row1 && py < c->h; py++) {
        double ft = (py - c->pad + 0.5) / ih;
        uint8_t *out = atlas + ((int64_t)(c->y + py) * s->size + c->x) * 4;
        for (int px = 0; px < c->w; px++) {
            double fs = (px - c->pad + 0.5) / iw, wp[3], sp[3] = {0, 0, 0}, n[3], rgb[3] = {base[0], base[1], base[2]}, lift = -1.0, ring[8][3];
            int have = 0;
            const MapTri *t = locate(s, c, fs, ft, w);
            if (c->map >= 0 && !(t && w[0] >= -1e-6 && w[1] >= -1e-6 && w[2] >= -1e-6)) t = nearest(s, c, fs, ft, w);
            world_at(c, t, w, fs, ft, wp);
            if (c->smooth) normal_at(s, c, t, w, fs, ft, n);
            else memcpy(n, c->n, sizeof(n));
            for (int i = 0; i < nl; i++) {
                const Light *l = lit[i].l;
                double d[3], nd, att = 1.0, maxt = 1e30;
                if (l->dir) {
                    d[0] = -l->a[0]; d[1] = -l->a[1]; d[2] = -l->a[2];
                    nd = dot(n, d);
                    if (nd <= 0.0) continue;
                } else {
                    double to[3] = {l->a[0] - wp[0], l->a[1] - wp[1], l->a[2] - wp[2]}, dist = len(to);
                    if (dist < 1e-6 || dist >= l->far_) continue;
                    d[0] = to[0] / dist; d[1] = to[1] / dist; d[2] = to[2] / dist;
                    nd = dot(n, d);
                    if (nd <= 0.0) continue;
                    if (dist > l->near_) { double span = l->far_ - l->near_; att = (l->far_ - dist) / (span > 1e-6 ? span : 1e-6); }
                    maxt = dist;
                }
                double vis = 1.0;
                if (lit[i].cast) {
                    if (lift < 0.0) {
                        lift = (c->smooth ? shadow_lift(s, c, t, w, wp, n) : 0.0) + 0.05;
                        if (!t) onto_chart(s, c, wp, sp);
                        else {
                            memcpy(sp, wp, sizeof(sp));
                            if (w[0] < 0.01 || w[1] < 0.01 || w[2] < 0.01) {
                                double in[3];
                                for (int k = 0; k < 3; k++) in[k] = (t->p[k] + t->p[3 + k] + t->p[6 + k]) / 3.0 - wp[k];
                                double q = len(in);
                                if (q > 1e-9) { double f = 0.1 / q; if (f > 0.5) f = 0.5; for (int k = 0; k < 3; k++) sp[k] += in[k] * f; }
                            }
                        }
                    }
                    double o[3] = {sp[0] + n[0] * lift, sp[1] + n[1] * lift, sp[2] + n[2] * lift};
                    const double *fn = t ? t->fn : c->n;
                    const int32_t *own = c->piece >= 0 && dot(fn, d) <= 0.0 ? s->pieces : 0;
                    rays++;
                    double lim = maxt < 1e29 ? maxt * 0.999 : 1e30;
                    int hit = blocked(s->grid, o, d, s->gap, lim, z, &lit[i].last, own, c->piece, s->own_gap > s->gap ? s->own_gap : s->gap), all = 1;
                    if (s->spread > 0.0) {
                        if (!have) { have = 1; around(s, c, z, n, o, (c->s1 - c->s0) / iw, (c->t1 - c->t0) / ih, ring); }
                        for (int k = 0; k < 8 && (k < 4 || (hit > 0 && hit < all)); k++) {
                            double e[3] = {d[0], d[1], d[2]}, far = lim;
                            if (!l->dir) {
                                for (int q = 0; q < 3; q++) e[q] = l->a[q] - ring[k][q];
                                far = len(e);
                                for (int q = 0; q < 3; q++) e[q] /= far;
                                far *= 0.999;
                            }
                            rays++;
                            all++;
                            hit += blocked(s->grid, ring[k], e, s->gap, far, z, &lit[i].last, own, c->piece, s->own_gap > s->gap ? s->own_gap : s->gap);
                        }
                    }
                    if (hit) {
                        vis = 1.0 - (1.0 - s->keep) * hit / all;
                        if (vis <= 0.0) continue;
                    }
                }
                double f = nd * att * vis * s->scale;
                for (int k = 0; k < 3; k++) rgb[k] += l->col[k] * f;
            }
            for (int k = 0; k < 3; k++) out[px * 4 + k] = byte_of(rgb[k]);
        }
    }
    free(lit);
    return rays;
}

API int32_t wb_soften(const Scene *s, int32_t ci) {
    const Chart *c = s->charts + ci;
    if (c->w - 2 * c->pad <= 0 || c->h - 2 * c->pad <= 0) return 1;
    if (s->soften <= 0 || c->w <= 2 || c->h <= 2) return 1;
    return soften(s->pages[c->page], s->size, c, s->soften);
}

API void wb_rays(const Grid *g, Scratch *z, const double *od, int32_t n, uint8_t *out) {
    for (int32_t i = 0; i < n; i++) out[i] = (uint8_t)blocked(g, od + (int64_t)i * 7, od + (int64_t)i * 7 + 3, 1e-4, od[(int64_t)i * 7 + 6], z, 0, 0, 0, 0.0);
}

typedef struct { int32_t x, y, w; } Seg;

typedef struct { Seg *s; int n; } Sky;

static int sky_add(Sky *k, Seg **tmp, int *cap, int x, int y, int w, int h) {
    if (k->n * 2 + 4 > *cap) {
        Seg *t = (Seg *)realloc(*tmp, sizeof(Seg) * (size_t)(k->n * 4 + 64));
        if (!t) return 0;
        *tmp = t; *cap = k->n * 4 + 64;
    }
    Seg *o = *tmp;
    int n = 0, put = 0;
    for (int i = 0; i <= k->n; i++) {
        if (!put && (i == k->n || k->s[i].x + k->s[i].w > x)) {
            if (i < k->n && k->s[i].x < x) { o[n].x = k->s[i].x; o[n].y = k->s[i].y; o[n++].w = x - k->s[i].x; }
            o[n].x = x; o[n].y = y + h; o[n++].w = w;
            put = 1;
        }
        if (i == k->n) break;
        Seg s = k->s[i];
        if (s.x + s.w <= x || s.x >= x + w) { o[n++] = s; continue; }
        if (s.x + s.w > x + w) { o[n].x = x + w; o[n].y = s.y; o[n++].w = s.x + s.w - (x + w); }
    }
    int m = 0;
    for (int i = 0; i < n; i++) {
        if (m && o[i].y == k->s[m - 1].y && k->s[m - 1].x + k->s[m - 1].w == o[i].x) k->s[m - 1].w += o[i].w;
        else k->s[m++] = o[i];
    }
    k->n = m;
    return 1;
}

API int32_t wb_pack(const int32_t *wh, const int32_t *group, int32_t ngroups, int32_t size, int32_t max_pages, int32_t *xy, int32_t *page) {
    int pages = 1, cap = 0, res = 0;
    Seg *tmp = 0, *save = (Seg *)malloc(sizeof(Seg) * (size_t)(size + 8));
    Sky *sky = (Sky *)calloc((size_t)max_pages, sizeof(Sky));
    if (!save || !sky) goto end;
    for (int i = 0; i < max_pages; i++) {
        sky[i].s = (Seg *)malloc(sizeof(Seg) * (size_t)(size + 8));
        if (!sky[i].s) goto end;
        sky[i].s[0].x = 0; sky[i].s[0].y = 0; sky[i].s[0].w = size; sky[i].n = 1;
    }
    for (int g = 0; g < ngroups; g++) {
        int a = group[g], b = group[g + 1], p = 0;
        for (;; p++) {
            if (p == pages) { if (pages >= max_pages) goto end; pages++; }
            Sky *k = sky + p;
            int n0 = k->n, ok = 1;
            memcpy(save, k->s, sizeof(Seg) * (size_t)n0);
            for (int i = a; i < b && ok; i++) {
                int w = wh[i * 2], h = wh[i * 2 + 1], bx = -1, by = 0;
                if (w > size || h > size) { ok = 0; break; }
                for (int q = 0; q < k->n; q++) {
                    int sx = k->s[q].x, y = 0, left = w;
                    if (sx + w > size) break;
                    for (int j = q; left > 0 && j < k->n; j++) {
                        if (k->s[j].y > y) y = k->s[j].y;
                        if (bx >= 0 && y >= by) break;
                        left -= k->s[j].w;
                    }
                    if (left > 0 || y + h > size) continue;
                    if (bx < 0 || y < by) { bx = sx; by = y; }
                }
                if (bx < 0) { ok = 0; break; }
                if (!sky_add(k, &tmp, &cap, bx, by, w, h)) goto end;
                xy[i * 2] = bx; xy[i * 2 + 1] = by;
            }
            if (ok) { for (int i = a; i < b; i++) page[i] = p; break; }
            memcpy(k->s, save, sizeof(Seg) * (size_t)n0); k->n = n0;
            if (p == pages - 1 && n0 == 1 && k->s[0].y == 0) goto end;
        }
    }
    res = pages;
end:
    if (sky) for (int i = 0; i < max_pages; i++) free(sky[i].s);
    free(sky); free(save); free(tmp);
    return res;
}
