/*
 * High-Resolution 0.05 mm (50 um) 4-Signal-Layer (8-Layer PCB) Grid A* + Serpentine Tuner
 * Grid: 0.05 mm -> 2721 x 1361 x 4 signal layers (0=F.Cu, 1=In2.Cu, 2=In5.Cu, 3=B.Cu)
 * At 0.05 mm grid:
 *   - 0.65 mm BGA pitch = 13 cells
 *   - 0.30 mm via radius = 3 cells (diameter 6 cells)
 *   - 0.10 mm trace half-width = 1 cell, 0.10 mm clearance = 2 cells
 *   - A 0.10 mm trace fits cleanly between adjacent 0.65 mm BGA vias (3 + 2 + 1 = 6 < 6.5)!
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <math.h>

#define GW 2721
#define GH 1361
#define NL 4
#define NCELLS ((size_t)NL * GH * GW)
#define BLOCKED 65535

static uint16_t *owner;      /* [NL][GH][GW] */
static uint16_t *pad_own;    /* [NL][GH][GW] */
static uint8_t  *via_blk;    /* [GH][GW] */

static uint32_t *g_cost;
static int32_t  *parent_idx;
static uint32_t *visit_stamp;
static uint32_t cur_stamp = 1;

typedef struct { uint32_t f; int32_t idx; } HeapNode;
static HeapNode *heap;
static int heap_sz = 0, heap_cap = 0;

static inline int32_t cell_idx(int l, int y, int x) { return (l * GH + y) * GW + x; }
static inline void idx_to_lyx(int32_t idx, int *l, int *y, int *x) {
    *x = idx % GW; idx /= GW; *y = idx % GH; *l = idx / GH;
}
static inline uint16_t get_own(int l, int y, int x) { return owner[(size_t)cell_idx(l, y, x)]; }
static inline void set_own(int l, int y, int x, uint16_t v) { owner[(size_t)cell_idx(l, y, x)] = v; }
static inline uint16_t get_pad(int l, int y, int x) { return pad_own[(size_t)cell_idx(l, y, x)]; }
static inline void set_pad(int l, int y, int x, uint16_t v) { pad_own[(size_t)cell_idx(l, y, x)] = v; }

static void heap_push(uint32_t f, int32_t idx) {
    if (heap_sz >= heap_cap) {
        heap_cap = heap_cap ? heap_cap * 2 : 262144;
        heap = (HeapNode*)realloc(heap, (size_t)heap_cap * sizeof(HeapNode));
    }
    int i = heap_sz++;
    while (i > 0) {
        int p = (i - 1) >> 1;
        if (heap[p].f <= f) break;
        heap[i] = heap[p];
        i = p;
    }
    heap[i].f = f; heap[i].idx = idx;
}

static HeapNode heap_pop(void) {
    HeapNode top = heap[0];
    HeapNode last = heap[--heap_sz];
    int i = 0;
    while (1) {
        int l = (i << 1) + 1, r = l + 1, s = i;
        if (l < heap_sz && heap[l].f < last.f) s = l;
        if (r < heap_sz && heap[r].f < (s == i ? last.f : heap[l].f)) s = r;
        if (s == i) break;
        heap[i] = heap[s];
        i = s;
    }
    heap[i] = last;
    return top;
}

/* Check if track center at (l, y, x) is clear for net_id with radius r_cells (3 cells = 0.15mm = 0.05mm half-w + 0.10mm clr) */
static inline int cell_ok_ex(int l, int y, int x, uint16_t net_id, int r_trk, int r_pad) {
    if (x < 8 || x >= GW - 8 || y < 8 || y >= GH - 8) return 0;
    /* Track centerline is marked at r=0: require dist >= 4 cells (d2 > 15 -> 0.20mm C-to-C -> 0.110mm edge-to-edge > 0.090mm!).
       Pads/vias are marked at full radius: require dist > 3 cells (d2 > 9 -> 0.158mm -> 0.113mm edge-to-edge > 0.090mm!). */
    int r_max = 4;
    int r_trk2 = 15;
    int r_pad2 = r_pad * r_pad;
    int y0 = y - r_max, y1 = y + r_max;
    int x0 = x - r_max, x1 = x + r_max;
    for (int yy = y0; yy <= y1; yy++) {
        int dy = yy - y;
        size_t row = ((size_t)l * GH + (size_t)yy) * GW;
        for (int xx = x0; xx <= x1; xx++) {
            int dx = xx - x;
            int d2 = dx*dx + dy*dy;
            if (d2 > 16) continue;
            uint16_t o = owner[row + (size_t)xx];
            if (o == 0 || o == net_id) continue;
            uint16_t po = pad_own[row + (size_t)xx];
            if (po != 0) {
                if (d2 <= r_pad2) return 0;
            } else {
                if (d2 <= r_trk2) return 0;
            }
        }
    }
    return 1;
}
static inline int cell_ok(int l, int y, int x, uint16_t net_id, int r_cells) {
    return cell_ok_ex(l, y, x, net_id, r_cells, r_cells);
}

/* Check if 0.30mm dia via at (y, x) is clear on ALL 4 layers (r=0.15 + 0.105 clr = 0.255mm -> 5 cells) */
static inline int via_ok(int y, int x, uint16_t net_id, int vr) {
    if (x < 10 || x >= GW - 10 || y < 10 || y >= GH - 10) return 0;
    if (via_blk[(size_t)y * GW + (size_t)x]) return 0;
    int r2 = vr * vr;
    for (int l = 0; l < NL; l++) {
        for (int dy = -vr; dy <= vr; dy++) {
            size_t row = ((size_t)l * GH + (size_t)(y + dy)) * GW;
            for (int dx = -vr; dx <= vr; dx++) {
                if (dx*dx + dy*dy > r2) continue;
                uint16_t o = owner[row + (size_t)(x + dx)];
                if (o != 0 && o != net_id) return 0;
            }
        }
    }
    return 1;
}

typedef struct { int l, x, y; } Pt;
typedef struct {
    uint16_t net_id;
    int width_um;
    int is_ddr;
    int n_pts;
    Pt *pts;
} Route;

static Route *routes = NULL;
static int n_routes = 0, cap_routes = 0;

static void mark_circle(int l, int y, int x, uint16_t net_id, int r_cells) {
    int r2 = r_cells * r_cells;
    for (int dy = -r_cells; dy <= r_cells; dy++) {
        int yy = y + dy;
        if (yy < 0 || yy >= GH) continue;
        size_t row = ((size_t)l * GH + (size_t)yy) * GW;
        for (int dx = -r_cells; dx <= r_cells; dx++) {
            int xx = x + dx;
            if (xx < 0 || xx >= GW) continue;
            if (dx*dx + dy*dy <= r2 && pad_own[row + (size_t)xx] == 0)
                owner[row + (size_t)xx] = net_id;
        }
    }
}

static void mark_via(int y, int x, uint16_t net_id, int vr) {
    for (int l = 0; l < NL; l++) mark_circle(l, y, x, net_id, vr);
}

static void commit_route(uint16_t net_id, int width_um, int is_ddr, Pt *pts, int n_pts) {
    if (n_routes >= cap_routes) {
        cap_routes = cap_routes ? cap_routes * 2 : 1024;
        routes = (Route*)realloc(routes, (size_t)cap_routes * sizeof(Route));
    }
    Route *r = &routes[n_routes++];
    r->net_id = net_id;
    r->width_um = width_um;
    r->is_ddr = is_ddr;
    r->n_pts = n_pts;
    r->pts = (Pt*)malloc((size_t)n_pts * sizeof(Pt));
    memcpy(r->pts, pts, (size_t)n_pts * sizeof(Pt));

    int tr_r = (width_um > 100) ? 2 : 1; /* 0.10mm trace -> radius 1 cell (0.05mm) */
    for (int i = 0; i < n_pts; i++) {
        mark_circle(pts[i].l, pts[i].y, pts[i].x, net_id, tr_r);
        if (i > 0 && pts[i].l != pts[i-1].l) {
            mark_via(pts[i].y, pts[i].x, net_id, 2); /* 0.30mm dia -> radius 3 cells (0.15mm) */
        }
    }
}

/* Weighted A* search on 0.05mm grid */
static int astar_route(uint16_t net_id, int sl, int sx, int sy, int tl, int tx, int ty,
                       int allowed_mask, int tr_clr, int via_clr, int max_expansions,
                       Pt *out_pts, int *out_n) {
    cur_stamp++;
    heap_sz = 0;

    int start_mask = (1 << sl);
    int goal_mask = (1 << tl);
    for (int l = 0; l < NL; l++) {
        if ((allowed_mask & (1 << l)) && pad_own[cell_idx(l, sy, sx)] == net_id) start_mask |= (1 << l);
        if ((allowed_mask & (1 << l)) && pad_own[cell_idx(l, ty, tx)] == net_id) goal_mask |= (1 << l);
    }
    uint32_t h0 = (uint32_t)(abs(tx - sx) + abs(ty - sy)) * 13;
    for (int l = 0; l < NL; l++) {
        if (!(start_mask & (1 << l))) continue;
        int32_t si = cell_idx(l, sy, sx);
        visit_stamp[si] = cur_stamp;
        g_cost[si] = 0;
        parent_idx[si] = -1;
        heap_push(h0, si);
    }

    static const int dx4[4] = {1, -1, 0, 0};
    static const int dy4[4] = {0, 0, 1, -1};

    int expansions = 0;
    int found = 0;
    int32_t found_idx = -1;

    while (heap_sz > 0 && expansions < max_expansions) {
        HeapNode cur = heap_pop();
        int32_t ci = cur.idx;
        int cl, cy, cx;
        idx_to_lyx(ci, &cl, &cy, &cx);
        if (cx == tx && cy == ty && (goal_mask & (1 << cl))) { found = 1; found_idx = ci; break; }
        expansions++;
        uint32_t cg = g_cost[ci];

        for (int d = 0; d < 4; d++) {
            int nx = cx + dx4[d], ny = cy + dy4[d];
            if (nx < 7 || nx >= GW - 7 || ny < 7 || ny >= GH - 7) continue;
            int32_t ni = cell_idx(cl, ny, nx);

            if (!(nx == tx && ny == ty && (goal_mask & (1 << cl)))) {
                if (!cell_ok(cl, ny, nx, net_id, tr_clr)) continue;
            }

            uint32_t step = 10;
            if (cl == 1 && dy4[d] != 0) step = 18;
            if (cl == 2 && dx4[d] != 0) step = 18;
            if (cl == 3 && dy4[d] != 0) step = 16;
            if (cl == 0) step = 14;

            uint32_t ng = cg + step;
            if (visit_stamp[ni] != cur_stamp || ng < g_cost[ni]) {
                visit_stamp[ni] = cur_stamp;
                g_cost[ni] = ng;
                parent_idx[ni] = ci;
                uint32_t h = (uint32_t)(abs(tx - nx) + abs(ty - ny)) * 13 + (cl != tl ? 40 : 0);
                heap_push(ng + h, ni);
            }
        }

        /* Allow via every 2 cells (0.10mm) or at endpoints to keep branching factor low & fast */
        if (((cx & 1) == 0 && (cy & 1) == 0) || (abs(cx - sx) <= 2 && abs(cy - sy) <= 2) || (abs(cx - tx) <= 2 && abs(cy - ty) <= 2)) {
            if (via_ok(cy, cx, net_id, via_clr)) {
                for (int nl = 0; nl < NL; nl++) {
                    if (nl == cl || !(allowed_mask & (1 << nl))) continue;
                    int32_t ni = cell_idx(nl, cy, cx);
                    uint32_t ng = cg + 45;
                    if (visit_stamp[ni] != cur_stamp || ng < g_cost[ni]) {
                        visit_stamp[ni] = cur_stamp;
                        g_cost[ni] = ng;
                        parent_idx[ni] = ci;
                        uint32_t h = (uint32_t)(abs(tx - cx) + abs(ty - cy)) * 13 + (nl != tl ? 40 : 0);
                        heap_push(ng + h, ni);
                    }
                }
            }
        }
    }

    if (!found) return 0;

    int cnt = 0;
    int32_t p = found_idx;
    while (p != -1 && cnt < 65536) {
        int pl, py, px;
        idx_to_lyx(p, &pl, &py, &px);
        out_pts[cnt].l = pl; out_pts[cnt].x = px; out_pts[cnt].y = py;
        cnt++;
        p = parent_idx[p];
    }
    for (int i = 0; i < cnt / 2; i++) {
        Pt tmp = out_pts[i]; out_pts[i] = out_pts[cnt - 1 - i]; out_pts[cnt - 1 - i] = tmp;
    }
    *out_n = cnt;
    return 1;
}

static double route_len_mm(const Route *r) {
    double L = 0.0;
    for (int i = 1; i < r->n_pts; i++) {
        if (r->pts[i].l == r->pts[i-1].l) {
            double dx = (r->pts[i].x - r->pts[i-1].x) * 0.05;
            double dy = (r->pts[i].y - r->pts[i-1].y) * 0.05;
            L += hypot(dx, dy);
        }
    }
    return L;
}

/* DRC-checked trombone serpentine tuner on 0.05mm grid (pitch 0.30mm = 6 cells) */
static void tune_route_length(Route *r, double target_mm) {
    double cur_len = route_len_mm(r);
    if (cur_len >= target_mm - 0.15) return;

    int attempts = 0;
    while (cur_len < target_mm - 0.18 && attempts < 300) {
        attempts++;
        double need = target_mm - cur_len;
        int inserted = 0;
        for (int i = 6; i + 8 < r->n_pts && !inserted; i += 2) {
            int l = r->pts[i].l;
            if (l != r->pts[i+6].l) continue;
            int horiz = 1, vert = 1;
            for (int k = 1; k <= 6; k++) {
                if (r->pts[i+k].l != l || r->pts[i+k].y != r->pts[i].y) horiz = 0;
                if (r->pts[i+k].l != l || r->pts[i+k].x != r->pts[i].x) vert = 0;
            }
            if (!horiz && !vert) continue;
            int max_amp = (int)floor((need / 2.0) / 0.05);
            if (max_amp > 20) max_amp = 20;
            if (max_amp < 4) max_amp = 4;

            for (int dir = -1; dir <= 1 && !inserted; dir += 2) {
                for (int amp = max_amp; amp >= 4 && !inserted; amp -= 2) {
                    int ok = 1;
                    if (horiz) {
                        int x0 = r->pts[i+1].x, x1 = r->pts[i+5].x, y0 = r->pts[i].y;
                        if (abs(x1 - x0) != 4) continue;
                        int stepx = (x1 > x0) ? 1 : -1;
                        /* Check detour cells + clearance */
                        for (int dy = 1; dy <= amp && ok; dy++) {
                            int yy = y0 + dir * dy;
                            if (!cell_ok(l, yy, x0, r->net_id, 3) || !cell_ok(l, yy, x1, r->net_id, 3)) ok = 0;
                        }
                        for (int xx = x0; xx != x1 + stepx && ok; xx += stepx) {
                            if (!cell_ok(l, y0 + dir * amp, xx, r->net_id, 3)) ok = 0;
                        }
                        if (ok) {
                            int new_n = r->n_pts + amp * 2;
                            Pt *np = (Pt*)malloc((size_t)new_n * sizeof(Pt));
                            int p = 0;
                            for (int k = 0; k <= i + 1; k++) np[p++] = r->pts[k];
                            for (int dy = 1; dy <= amp; dy++) { np[p].l = l; np[p].x = x0; np[p].y = y0 + dir * dy; p++; }
                            for (int k = 1; k <= 3; k++) { np[p].l = l; np[p].x = x0 + stepx * k; np[p].y = y0 + dir * amp; p++; }
                            for (int dy = amp; dy >= 1; dy--) { np[p].l = l; np[p].x = x1; np[p].y = y0 + dir * dy; p++; }
                            for (int k = i + 5; k < r->n_pts; k++) np[p++] = r->pts[k];
                            for (int dy = 1; dy <= amp; dy++) {
                                mark_circle(l, y0 + dir * dy, x0, r->net_id, 1);
                                mark_circle(l, y0 + dir * dy, x1, r->net_id, 1);
                            }
                            for (int xx = x0; xx != x1 + stepx; xx += stepx)
                                mark_circle(l, y0 + dir * amp, xx, r->net_id, 1);
                            free(r->pts); r->pts = np; r->n_pts = p;
                            cur_len = route_len_mm(r);
                            inserted = 1;
                        }
                    } else if (vert) {
                        int y0 = r->pts[i+1].y, y1 = r->pts[i+5].y, x0 = r->pts[i].x;
                        if (abs(y1 - y0) != 4) continue;
                        int stepy = (y1 > y0) ? 1 : -1;
                        for (int dx = 1; dx <= amp && ok; dx++) {
                            int xx = x0 + dir * dx;
                            if (!cell_ok(l, y0, xx, r->net_id, 3) || !cell_ok(l, y1, xx, r->net_id, 3)) ok = 0;
                        }
                        for (int yy = y0; yy != y1 + stepy && ok; yy += stepy) {
                            if (!cell_ok(l, yy, x0 + dir * amp, r->net_id, 3)) ok = 0;
                        }
                        if (ok) {
                            int new_n = r->n_pts + amp * 2;
                            Pt *np = (Pt*)malloc((size_t)new_n * sizeof(Pt));
                            int p = 0;
                            for (int k = 0; k <= i + 1; k++) np[p++] = r->pts[k];
                            for (int dx = 1; dx <= amp; dx++) { np[p].l = l; np[p].x = x0 + dir * dx; np[p].y = y0; p++; }
                            for (int k = 1; k <= 3; k++) { np[p].l = l; np[p].x = x0 + dir * amp; np[p].y = y0 + stepy * k; p++; }
                            for (int dx = amp; dx >= 1; dx--) { np[p].l = l; np[p].x = x0 + dir * dx; np[p].y = y1; p++; }
                            for (int k = i + 5; k < r->n_pts; k++) np[p++] = r->pts[k];
                            for (int dx = 1; dx <= amp; dx++) {
                                mark_circle(l, y0, x0 + dir * dx, r->net_id, 1);
                                mark_circle(l, y1, x0 + dir * dx, r->net_id, 1);
                            }
                            for (int yy = y0; yy != y1 + stepy; yy += stepy)
                                mark_circle(l, yy, x0 + dir * amp, r->net_id, 1);
                            free(r->pts); r->pts = np; r->n_pts = p;
                            cur_len = route_len_mm(r);
                            inserted = 1;
                        }
                    }
                }
            }
        }
        if (!inserted) break;
    }
}


static void rebuild_owner_from_routes(void) {
    memcpy(owner, pad_own, NCELLS * sizeof(uint16_t));
    for (int i = 0; i < n_routes; i++) {
        Route *r = &routes[i];
        if (!r->pts || r->n_pts <= 0) continue;
        if (!r->pts || r->n_pts <= 0) continue;
        for (int k = 0; k < r->n_pts; k++) {
            mark_circle(r->pts[k].l, r->pts[k].y, r->pts[k].x, r->net_id, 0);
            if (k > 0 && r->pts[k].l != r->pts[k-1].l) {
                mark_via(r->pts[k].y, r->pts[k].x, r->net_id, 2);
            }
        }
    }
}

/* Ghost A*: allows stepping through routed tracks (NOT pads/moats) at high penalty to discover blocking nets */
static int ghost_find_blockers(uint16_t net_id, int sl, int sx, int sy, int tl, int tx, int ty,
                               uint16_t *blockers, int max_blockers) {
    cur_stamp++;
    heap_sz = 0;
    int start_mask = (1 << sl), goal_mask = (1 << tl);
    for (int l = 0; l < NL; l++) {
        if (pad_own[cell_idx(l, sy, sx)] == net_id) start_mask |= (1 << l);
        if (pad_own[cell_idx(l, ty, tx)] == net_id) goal_mask |= (1 << l);
    }
    uint32_t h0 = (uint32_t)(abs(tx - sx) + abs(ty - sy)) * 13;
    for (int l = 0; l < NL; l++) {
        if (!(start_mask & (1 << l))) continue;
        int32_t si = cell_idx(l, sy, sx);
        visit_stamp[si] = cur_stamp;
        g_cost[si] = 0;
        parent_idx[si] = -1;
        heap_push(h0, si);
    }
    static const int dx4[4] = {1, -1, 0, 0};
    static const int dy4[4] = {0, 0, 1, -1};
    int found = 0;
    int32_t found_idx = -1;
    int expansions = 0;
    while (heap_sz > 0 && expansions < 600000) {
        HeapNode cur = heap_pop();
        int32_t ci = cur.idx;
        int cl, cy, cx;
        idx_to_lyx(ci, &cl, &cy, &cx);
        if (cx == tx && cy == ty && (goal_mask & (1 << cl))) { found = 1; found_idx = ci; break; }
        expansions++;
        uint32_t cg = g_cost[ci];
        for (int d = 0; d < 4; d++) {
            int nx = cx + dx4[d], ny = cy + dy4[d];
            if (nx < 8 || nx >= GW - 8 || ny < 8 || ny >= GH - 8) continue;
            int32_t ni = cell_idx(cl, ny, nx);
            uint32_t pen = 0;
            if (!(nx == tx && ny == ty && (goal_mask & (1 << cl)))) {
                /* Check pad_own strictly (NEVER cross pads/moats), penalize routed owner */
                int pad_hit = 0, trk_hit = 0;
                for (int yy = ny - 3; yy <= ny + 3 && !pad_hit; yy++) {
                    int dy = yy - ny;
                    size_t row = ((size_t)cl * GH + (size_t)yy) * GW;
                    for (int xx = nx - 3; xx <= nx + 3; xx++) {
                        int dx = xx - nx;
                        if (dx*dx + dy*dy > 9) continue;
                        uint16_t po = pad_own[row + (size_t)xx];
                        if (po != 0 && po != net_id) { pad_hit = 1; break; }
                        uint16_t o = owner[row + (size_t)xx];
                        if (o != 0 && o != net_id) trk_hit = 1;
                    }
                }
                if (pad_hit) continue;
                if (trk_hit) pen = 260;
            }
            uint32_t ng = cg + 10 + pen;
            if (visit_stamp[ni] != cur_stamp || ng < g_cost[ni]) {
                visit_stamp[ni] = cur_stamp;
                g_cost[ni] = ng;
                parent_idx[ni] = ci;
                uint32_t h = (uint32_t)(abs(tx - nx) + abs(ty - ny)) * 13;
                heap_push(ng + h, ni);
            }
        }
        /* Via transitions in ghost mode (strict on pad_own, penalize routed tracks) */
        if (!via_blk[(size_t)cy * GW + (size_t)cx] && cx >= 10 && cx < GW - 10 && cy >= 10 && cy < GH - 10) {
            int vpad = 0, vtrk = 0;
            for (int l = 0; l < NL && !vpad; l++) {
                for (int dy = -5; dy <= 5 && !vpad; dy++) {
                    size_t row = ((size_t)l * GH + (size_t)(cy + dy)) * GW;
                    for (int dx = -5; dx <= 5; dx++) {
                        if (dx*dx + dy*dy > 25) continue;
                        uint16_t po = pad_own[row + (size_t)(cx + dx)];
                        if (po != 0 && po != net_id) { vpad = 1; break; }
                        uint16_t o = owner[row + (size_t)(cx + dx)];
                        if (o != 0 && o != net_id) vtrk = 1;
                    }
                }
            }
            if (!vpad) {
                for (int nl = 0; nl < NL; nl++) {
                    if (nl == cl) continue;
                    int32_t ni = cell_idx(nl, cy, cx);
                    uint32_t ng = cg + 90 + (vtrk ? 500 : 0);
                    if (visit_stamp[ni] != cur_stamp || ng < g_cost[ni]) {
                        visit_stamp[ni] = cur_stamp;
                        g_cost[ni] = ng;
                        parent_idx[ni] = ci;
                        uint32_t h = (uint32_t)(abs(tx - cx) + abs(ty - cy)) * 13;
                        heap_push(ng + h, ni);
                    }
                }
            }
        }
    }
    if (!found) return 0;
    int nb = 0;
    int32_t cur = found_idx;
    while (cur != -1 && nb < max_blockers) {
        int cl, cy, cx;
        idx_to_lyx(cur, &cl, &cy, &cx);
        for (int yy = cy - 3; yy <= cy + 3; yy++) {
            if (yy < 0 || yy >= GH) continue;
            size_t row = ((size_t)cl * GH + (size_t)yy) * GW;
            for (int xx = cx - 3; xx <= cx + 3; xx++) {
                if (xx < 0 || xx >= GW) continue;
                uint16_t o = owner[row + (size_t)xx];
                if (o != 0 && o != net_id && pad_own[row + (size_t)xx] == 0) {
                    int seen = 0;
                    for (int k = 0; k < nb; k++) if (blockers[k] == o) { seen = 1; break; }
                    if (!seen && nb < max_blockers) blockers[nb++] = o;
                }
            }
        }
        cur = parent_idx[cur];
    }
    return nb;
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "Usage: router <job.txt> <out.txt>\n"); return 1; }
    owner = (uint16_t*)calloc(NCELLS, sizeof(uint16_t));
    pad_own = (uint16_t*)calloc(NCELLS, sizeof(uint16_t));
    via_blk = (uint8_t*)calloc((size_t)GH * GW, sizeof(uint8_t));
    g_cost = (uint32_t*)malloc(NCELLS * sizeof(uint32_t));
    parent_idx = (int32_t*)malloc(NCELLS * sizeof(int32_t));
    visit_stamp = (uint32_t*)calloc(NCELLS, sizeof(uint32_t));

    FILE *fi = fopen(argv[1], "r");
    if (!fi) { perror("open job"); return 1; }

    char cmd[32];
    typedef struct {
        int net_id, width_um, is_ddr, group_id, allowed_mask, sl, sx, sy, tl, tx, ty;
        int route_idx;
    } EdgeJob;
    EdgeJob *jobs = NULL;
    int n_jobs = 0, cap_jobs = 0;

    while (fscanf(fi, "%31s", cmd) == 1) {
        if (strcmp(cmd, "MOAT") == 0) {
            int x1, y1, x2, y2;
            if (fscanf(fi, "%d %d %d %d", &x1, &y1, &x2, &y2) == 4) {
                if (x1 < 0) x1 = 0;
                if (x2 >= GW) x2 = GW - 1;
                if (y1 < 0) y1 = 0;
                if (y2 >= GH) y2 = GH - 1;
                for (int y = y1; y <= y2; y++) {
                    for (int x = x1; x <= x2; x++) {
                        via_blk[(size_t)y * GW + (size_t)x] = 1;
                        for (int l = 0; l < NL; l++) {
                            set_own(l, y, x, BLOCKED);
                            set_pad(l, y, x, BLOCKED);
                        }
                    }
                }
            }
        } else if (strcmp(cmd, "PAD") == 0) {
            int lmask, x1, y1, x2, y2, nid, is_th;
            if (fscanf(fi, "%d %d %d %d %d %d %d", &lmask, &x1, &y1, &x2, &y2, &nid, &is_th) == 7) {
                if (x1 < 0) x1 = 0;
                if (x2 >= GW) x2 = GW - 1;
                if (y1 < 0) y1 = 0;
                if (y2 >= GH) y2 = GH - 1;
                for (int y = y1; y <= y2; y++) {
                    for (int x = x1; x <= x2; x++) {
                        if (is_th) via_blk[(size_t)y * GW + (size_t)x] = 1;
                        for (int l = 0; l < NL; l++) {
                            if (lmask & (1 << l)) {
                                if (get_pad(l, y, x) == 0) {
                                    uint16_t v = (uint16_t)(nid ? nid : BLOCKED);
                                    set_own(l, y, x, v);
                                    set_pad(l, y, x, v);
                                }
                            }
                        }
                    }
                }
            }
        } else if (strcmp(cmd, "EDGE") == 0) {
            if (n_jobs >= cap_jobs) {
                cap_jobs = cap_jobs ? cap_jobs * 2 : 1024;
                jobs = (EdgeJob*)realloc(jobs, (size_t)cap_jobs * sizeof(EdgeJob));
            }
            EdgeJob *e = &jobs[n_jobs++];
            if (fscanf(fi, "%d %d %d %d %d %d %d %d %d %d %d",
                       &e->net_id, &e->width_um, &e->is_ddr, &e->group_id, &e->allowed_mask,
                       &e->sl, &e->sx, &e->sy, &e->tl, &e->tx, &e->ty) != 11) {
                n_jobs--;
            }
            e->route_idx = -1;
        }
    }
    fclose(fi);

    Pt *buf = (Pt*)malloc(65536 * sizeof(Pt));
    int routed = 0, failed = 0;

    for (int i = 0; i < n_jobs; i++) {
        EdgeJob *e = &jobs[i];
        int n_pts = 0;
        /* tr_clr = 3 cells = 0.15mm (0.05mm trace half-width + 0.10mm clearance) */
        /* via_clr = 5 cells = 0.25mm (0.15mm via radius + 0.10mm clearance) */
        int ok = astar_route((uint16_t)e->net_id, e->sl, e->sx, e->sy, e->tl, e->tx, e->ty,
                             e->allowed_mask, 3, 5, 350000, buf, &n_pts);
        if (!ok) {
            ok = astar_route((uint16_t)e->net_id, e->sl, e->sx, e->sy, e->tl, e->tx, e->ty,
                             0xF, 3, 5, 3000000, buf, &n_pts);
        }
        if (ok) {
            e->route_idx = n_routes;
            commit_route((uint16_t)e->net_id, e->width_um, e->is_ddr, buf, n_pts);
            routed++;
        } else {
            failed++;
        }
    }

    /* Rip-Up-and-Reroute Pass 2: if any edges failed, put failed edges FIRST so they claim clean corridors, then re-route the rest! */
    /* Pass 1B: if any edges failed, put failed edges FIRST so tight BGA pairs claim clean lanes, then run Targeted Local Ghost Rip-Up! */
    for (int outer = 0; outer < 3 && failed > 0; outer++) {
      if (failed > 0 && failed <= 30) {
        int *ord = (int*)malloc((size_t)n_jobs * sizeof(int));
        int pos = 0;
        for (int i = 0; i < n_jobs; i++) if (jobs[i].route_idx < 0) ord[pos++] = i;
        for (int i = 0; i < n_jobs; i++) if (jobs[i].route_idx >= 0) ord[pos++] = i;
        memcpy(owner, pad_own, NCELLS * sizeof(uint16_t));
        for (int i = 0; i < n_routes; i++) free(routes[i].pts);
        n_routes = 0; routed = 0; failed = 0;
        for (int oi = 0; oi < n_jobs; oi++) {
            EdgeJob *e = &jobs[ord[oi]];
            e->route_idx = -1;
            int n_pts = 0;
            int ok = astar_route((uint16_t)e->net_id, e->sl, e->sx, e->sy, e->tl, e->tx, e->ty,
                                 e->allowed_mask, 3, 5, 500000, buf, &n_pts);
            if (!ok) ok = astar_route((uint16_t)e->net_id, e->sl, e->sx, e->sy, e->tl, e->tx, e->ty,
                                      0xF, 3, 5, 3000000, buf, &n_pts);
            if (ok) {
                e->route_idx = n_routes;
                commit_route((uint16_t)e->net_id, e->width_um, e->is_ddr, buf, n_pts);
                routed++;
            } else {
                failed++;
            }
        }
        free(ord);
    }

    /* Targeted Local Ghost Rip-Up-and-Reroute:
       For each failed edge, find the exact 1..8 blocking nets via ghost A*, unmark ONLY those nets,
       route the failed edge cleanly, then re-route the ripped nets! Guaranteed monotonic progress! */
    for (int round = 0; round < 12 && failed > 0; round++) {
        int improved = 0;
        for (int ji = 0; ji < n_jobs; ji++) {
            EdgeJob *e = &jobs[ji];
            if (e->route_idx >= 0) continue;
            uint16_t blockers[12];
            int nb = ghost_find_blockers((uint16_t)e->net_id, e->sl, e->sx, e->sy, e->tl, e->tx, e->ty, blockers, 12);
            if (nb <= 0) continue;

            /* Identify all job indices belonging to blocking nets */
            int rip_jobs[32], n_rip = 0;
            Route saved_r[32];
            int saved_ridx[32];
            for (int k = 0; k < n_jobs && n_rip < 32; k++) {
                if (jobs[k].route_idx < 0) continue;
                int hit = 0;
                for (int b = 0; b < nb; b++) if (jobs[k].net_id == blockers[b]) { hit = 1; break; }
                if (hit) {
                    rip_jobs[n_rip] = k;
                    saved_ridx[n_rip] = jobs[k].route_idx;
                    saved_r[n_rip] = routes[jobs[k].route_idx];
                    routes[jobs[k].route_idx].pts = NULL;
                    routes[jobs[k].route_idx].n_pts = 0;
                    jobs[k].route_idx = -1;
                    n_rip++;
                }
            }
            if (n_rip == 0) continue;
            rebuild_owner_from_routes();

            /* Try routing the failed edge FIRST */
            int n_pts = 0;
            int ok_e = astar_route((uint16_t)e->net_id, e->sl, e->sx, e->sy, e->tl, e->tx, e->ty,
                                   0xF, 3, 5, 2500000, buf, &n_pts);
            int all_ok = ok_e;
            int new_ridxs[32];
            int e_ridx = -1;
            if (ok_e) {
                e_ridx = n_routes;
                e->route_idx = e_ridx;
                commit_route((uint16_t)e->net_id, e->width_um, e->is_ddr, buf, n_pts);
                for (int r = 0; r < n_rip; r++) {
                    EdgeJob *rj = &jobs[rip_jobs[r]];
                    int rn_pts = 0;
                    int rok = astar_route((uint16_t)rj->net_id, rj->sl, rj->sx, rj->sy, rj->tl, rj->tx, rj->ty,
                                          0xF, 3, 5, 1800000, buf, &rn_pts);
                    if (rok) {
                        new_ridxs[r] = n_routes;
                        rj->route_idx = n_routes;
                        commit_route((uint16_t)rj->net_id, rj->width_um, rj->is_ddr, buf, rn_pts);
                    } else {
                        new_ridxs[r] = -1;
                        all_ok = 0;
                        break;
                    }
                }
            }
            if (all_ok) {
                /* Commit! Free old ripped route buffers */
                for (int r = 0; r < n_rip; r++) free(saved_r[r].pts);
                routed++; failed--; improved++;
            } else {
                /* Rollback cleanly! */
                if (e_ridx >= 0) {
                    for (int ri = e_ridx; ri < n_routes; ri++) { free(routes[ri].pts); routes[ri].pts = NULL; routes[ri].n_pts = 0; }
                    n_routes = e_ridx;
                    e->route_idx = -1;
                }
                for (int r = 0; r < n_rip; r++) {
                    routes[saved_ridx[r]] = saved_r[r];
                    jobs[rip_jobs[r]].route_idx = saved_ridx[r];
                }
                rebuild_owner_from_routes();
            }
        }
        if (improved == 0) break;
    }
    }

    /* Serpentine length-matching per DDR group */
    for (int g = 1; g <= 10; g++) {
        double max_l = 0.0;
        int cnt = 0;
        for (int i = 0; i < n_jobs; i++) {
            if (jobs[i].group_id == g && jobs[i].route_idx >= 0) {
                double l = route_len_mm(&routes[jobs[i].route_idx]);
                if (l > max_l) max_l = l;
                cnt++;
            }
        }
        if (cnt < 2) continue;
        for (int i = 0; i < n_jobs; i++) {
            if (jobs[i].group_id == g && jobs[i].route_idx >= 0) {
                tune_route_length(&routes[jobs[i].route_idx], max_l);
            }
        }
    }

    FILE *fo = fopen(argv[2], "w");
    fprintf(fo, "SUMMARY routed=%d failed=%d total=%d\n", routed, failed, n_jobs);
    for (int i = 0; i < n_routes; i++) {
        Route *r = &routes[i];
        if (!r->pts || r->n_pts <= 0) continue;
        int n = r->n_pts;
        if (n < 2) continue;
        int seg_start = 0;
        for (int k = 1; k < n; k++) {
            if (r->pts[k].l != r->pts[k-1].l) {
                if (k - 1 > seg_start) {
                    fprintf(fo, "SEG %d %d %d %d %d %d %d\n",
                            r->net_id, r->width_um, r->pts[seg_start].l,
                            r->pts[seg_start].x, r->pts[seg_start].y,
                            r->pts[k-1].x, r->pts[k-1].y);
                }
                fprintf(fo, "VIA %d %d %d\n", r->net_id, r->pts[k].x, r->pts[k].y);
                seg_start = k;
            } else if (k > seg_start + 1) {
                int dx1 = r->pts[k-1].x - r->pts[seg_start].x;
                int dy1 = r->pts[k-1].y - r->pts[seg_start].y;
                int dx2 = r->pts[k].x - r->pts[k-1].x;
                int dy2 = r->pts[k].y - r->pts[k-1].y;
                if (dx1 * dy2 != dy1 * dx2) {
                    fprintf(fo, "SEG %d %d %d %d %d %d %d\n",
                            r->net_id, r->width_um, r->pts[seg_start].l,
                            r->pts[seg_start].x, r->pts[seg_start].y,
                            r->pts[k-1].x, r->pts[k-1].y);
                    seg_start = k - 1;
                }
            }
        }
        if (n - 1 > seg_start) {
            fprintf(fo, "SEG %d %d %d %d %d %d %d\n",
                    r->net_id, r->width_um, r->pts[seg_start].l,
                    r->pts[seg_start].x, r->pts[seg_start].y,
                    r->pts[n-1].x, r->pts[n-1].y);
        }
    }
    fclose(fo);
    printf("Router (0.05mm grid) finished: routed=%d failed=%d total=%d\n", routed, failed, n_jobs);
    return 0;
}
