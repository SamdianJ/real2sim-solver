"""A CUDA implementation of the C10 task predicates, history and reward.

Three passes over *the same tape* as the original host audit: one thread per
sample groups contact forces, one per carton scans opposed grip and support in
time order, one per world evaluates the tray and task. No position is written
to the physics state. This backend reports the training predicates. The CPU
audit remains the source for richer diagnostics and independent verification.

Native functions are compiled by Warp for both CPU and CUDA. The tape and
rotation convention are float32. Accumulate forces, times and geometry tests
in double precision, following the CPU reference's type transitions.
"""

from math import ceil, cos, radians

import numpy as np
import warp as wp

from ..config import Task
from ..gusset import dimensions
from . import tape

wp.set_module_options({"fuse_fp": False, "fast_math": False})


@wp.struct
class Layout:
    # Device indices and constants from the original model and ContactAudit.
    codes: wp.array2d[int]
    palms: wp.array[int]
    shoulders: wp.array2d[wp.float64]
    boxes: wp.array[int]
    reserves: wp.array[int]
    walls: wp.array[int]
    lower: wp.array[int]
    face: wp.array[int]
    reserve_q: wp.array[int]
    diag: wp.array[int]
    seam: wp.array[int]
    join: wp.array[int]
    bend: wp.array[int]
    # Tape offsets
    ten: int
    pos: int
    quat: int
    eqid: int
    eq: int
    tray: int
    tray_y: int
    tray_dof: int
    horizon: int
    dwell: int
    # Physical parameters
    dt: wp.float64
    period: wp.float64
    tool: wp.float64
    reach: wp.float64
    deck_z: wp.float64
    feed_x: wp.float64
    feed_y: wp.float64
    table_edge: wp.float64
    tray_x: wp.float64
    tray_h: wp.float64
    tray_weight: wp.float64
    radius_x: wp.float64
    radius_y: wp.float64
    gusset: wp.float64
    board: wp.float64
    floor: wp.float64
    width: wp.float64
    depth: wp.float64
    height: wp.float64
    weight: wp.float64
    toe_height: wp.float64
    toe_width: wp.float64
    lower_stroke: wp.float64
    face_stroke: wp.float64
    angle: wp.float64
    yaw: wp.float64
    fold: wp.float64
    opened: wp.float64
    open_tol: wp.float64
    slot: wp.float64
    slots: int
    goal: int
    dwell_s: wp.float64


@wp.struct
class Tray:
    draw_m: wp.float64
    draw_work: wp.float64
    draw_time: wp.float64
    drawn: int
    tray_moved: int
    tray_lift_s: wp.float64
    tray_peak_lift_s: wp.float64
    tray_continuous_s: wp.float64
    from_x: wp.float64
    from_y: wp.float64
    pair_load_s: wp.float64
    open_together: int
    free_open_s: wp.float64
    longest_free_open_s: wp.float64
    depth: wp.float64
    potential: wp.float64
    net_progress: wp.float64
    steps: int
    streak: int


@wp.struct
class Carton:
    # Persistent per-hand latches and carry origin.
    by_hand: wp.vec2d
    deck_time: wp.vec2d
    origin_x: wp.vec2d
    origin_y: wp.vec2d
    in_transit: wp.vec2i
    carried: int
    lifted: int
    delivered: int
    # Final geometry and contact predicates, overwritten every interval.
    supported: int
    seated: int
    packed: int
    stock: int
    center: wp.vec3d
    min_margin: wp.float64
    clearance: wp.float64


@wp.struct
class Sample:
    numerical: int
    violation: int
    depth: wp.float64
    ground: int
    touch: int
    no_support: int
    paper: int
    held: int
    pair: int
    support: wp.float64
    vertical: wp.float64
    pull: wp.float64


@wp.struct
class Outcome:
    # Separate engine faults, physically invalid actions and ordinary failure.
    steps: int
    success: int
    packed: int
    integrity: int
    spilled: int
    setup: int
    flat: int
    opened: int
    hands_off: int
    streak: int
    depth: wp.float64
    potential: wp.float64


def layout(env):
    t, a = env.task, env.audit
    if t != Task.gusset() or a.n != 10 or a._bins != 65 or t.substeps != 80:
        raise ValueError("device scoring requires the full nominal C10 task")
    if (tape.NE, tape.WIDTH, t.tilt_tolerance_deg) != (50, 16, 4):
        raise ValueError("unexpected contact or orientation layout")
    np.testing.assert_array_equal(a.connections, np.r_[0:6, 7:13])
    np.testing.assert_array_equal(a.sync, [6, 13])
    # Bit 11: pad is geom0. Bit 12: contact between the tray and its support.
    if a.a.min() < 0 or a.a.max() >= 65 or a.panel.min() < 0 or a.panel.max() > 8:
        raise ValueError("invalid contact classification")
    codes = a.a + (a.panel.astype(np.int32) << 7)
    codes |= a.pad_geoms[:, None].astype(np.int32) << 11
    supported = (a.support_mask[:, None] + a.support_mask[None, :]) == 3
    codes |= supported.astype(np.int32) << 12
    c = Layout()
    c.codes = wp.array(codes, dtype=int)
    c.shoulders = wp.array(np.ascontiguousarray(a.shoulders), dtype=wp.float64)
    for name, key, size in [
        ("palms", "palms", 2),
        ("boxes", "box_ids", 10),
        ("reserves", "reserve_ids", 10),
        ("walls", "wq", 4),
        ("lower", "lower_q", 20),
        ("face", "face_q", 20),
        ("reserve_q", "reserve_hinges", 40),
        ("diag", "diag_ids", 4),
        ("seam", "seam_ids", 4),
        ("join", "join_ids", 12),
        ("bend", "flex_ids", 26),
    ]:
        values = np.asarray(getattr(a, key), np.int32)
        if values.shape != (size,):
            raise ValueError(f"unexpected {key} shape")
        setattr(c, name, wp.array(values, dtype=int))
    c.ten, c.pos, c.quat, c.eqid, c.eq = tape.T, tape.X, tape.R, tape.I, tape.E
    c.tray, c.tray_y = a.tray_body, int(a.tray_y)
    c.tray_dof = int(env.model.joint("tray").dofadr[0])
    c.horizon = ceil(t.horizon_s / t.control_dt)
    c.dwell = ceil(t.dwell / t.control_dt)
    c.dt, c.period = t.dt, t.control_dt
    c.tool, c.reach = t.tool_to_wrist, t.reach_limit
    c.deck_z, c.tray_weight = float(a.initial_deck_z), float(a.tray_weight)
    c.feed_x, c.feed_y = t.feed_x, t.tray_start[1] + t.feed_stagger
    c.table_edge = t.table_y - t.table_depth / 2
    c.radius_x, c.radius_y, c.gusset, _ = dimensions(t)
    for name in (
        "tray_x",
        "tray_h",
        "floor",
        "board",
        "width",
        "depth",
        "height",
        "toe_height",
        "toe_width",
        "lower_stroke",
        "face_stroke",
        "slot",
        "slots",
    ):
        setattr(c, name, getattr(t, name))
    c.weight = t.mass * 9.81
    c.angle, c.yaw = cos(radians(t.tilt_tolerance_deg)), cos(radians(6))
    c.fold, c.opened, c.open_tol = t.fold_angle, t.open_angle, radians(8)
    c.goal, c.dwell_s = t.count, t.dwell
    return c


def history(e):
    a = e.audit
    if e.done or e.spilled or not a.integrity or not e.valid_last_step:
        raise ValueError("invalid initial audit state")
    tray = Tray()
    for name in (
        "draw_m",
        "draw_work",
        "draw_time",
        "tray_lift_s",
        "tray_peak_lift_s",
        "tray_continuous_s",
        "pair_load_s",
        "free_open_s",
        "longest_free_open_s",
        "depth",
    ):
        setattr(tray, name, float(getattr(a, name)))
    for name in ("drawn", "tray_moved", "open_together"):
        setattr(tray, name, int(getattr(a, name)))
    if a.tray_from is not None:
        tray.from_x, tray.from_y = map(float, a.tray_from)
    tray.steps, tray.streak = e.steps, e.streak
    tray.net_progress, tray.potential = float(e.net_progress), float(e.potential)
    boxes = []
    for j in range(a.n):
        b = Carton()
        if not np.array_equal(a.by_hand[:, j] > 0, a.active[:, j]):
            raise ValueError("invalid grip clock")
        b.by_hand = wp.vec2d(*a.by_hand[:, j])
        b.deck_time = wp.vec2d(*a.deck_time[:, j])
        b.origin_x = wp.vec2d(*a.hold_start[:, j, 0])
        b.origin_y = wp.vec2d(*a.hold_start[:, j, 1])
        b.in_transit = wp.vec2i(*map(int, a.in_transit[:, j]))
        b.carried, b.lifted, b.delivered = (
            int(a.carried[j]),
            int(a.lifted[j]),
            int(a.delivered[j]),
        )
        boxes.append(b)
    return tray, boxes


# Loads: 65 native audit bins, then 44 [normal xyz, total vertical] vectors
# for four tray pads and forty pad-carton labels. No peak pooling in time.
LOADS = 65 + 44 * 4


@wp.func_native(r"""
    const auto* stats=&wp::index(meta,w,j,0);
    const auto* state=&wp::index(record,w,j,0);
    auto& sample=wp::index(samples,w,j);
    auto* sum=&wp::index(loads,w,j,0);
    const int count=stats[4];
    sample.numerical=stats[0]!=0 || stats[3]!=50 || (stats[5]&3)!=0 ||
        count<0 || count>capacity;
    sample.violation=(stats[5]&4)!=0;
    sample.depth=0.0;
    sample.support=0.0;
    sample.pull=0.0;
    double panel[8]={};
    for(int k=0;k<count && k<capacity;++k) {
        const auto* c=&wp::index(contacts,w,j,k,0);
        if(c[2]<-sample.depth) sample.depth=-c[2];
        if(c[3]<0.0f) continue;
        const int label=wp::index(cfg.codes,static_cast<int>(c[0]),static_cast<int>(c[1]));
        const int code=label&127, wall=(label>>7)&15;
        const double sign=(label&2048)?1.0:-1.0;
        const double fn=c[4];
        sum[code]+=fn;
        if(fn>120.0) sample.violation=1;
        if(label&4096) sample.support+=fn;
        if(wall) panel[wall-1]+=fn;
        if(wall==1 || wall==5)
            for(int i=0;i<3;++i) sample.pull-=sign*c[4+i]*c[8+3*i];
        if((code>=7 && code<11) || code>=25) {
            const int pad=code>=25?code-21:code-7;
            for(int i=0;i<3;++i) {
                sum[65+4*pad+i]+=sign*fn*c[7+i];
                sum[65+4*pad+3]+=sign*c[4+i]*c[9+3*i];
            }
        }
    }
    bool bad=sample.depth>0.0016 || sum[2]>60.0 || sum[3]>20.0 || sum[4]>60.0;
    sample.ground=sum[6]>0.0;
    sample.no_support=sum[1]<0.1;
    sample.paper=sum[5]>0.01;
    for(int i=15;i<25;++i) if(sum[i]>0.01) sample.paper=1;
    double tray_touch=0.0, box_touch=0.0;
    for(int i=7;i<11;++i) {
        tray_touch+=sum[i];
        bad=bad || sum[i]>60.0;
    }
    for(int i=25;i<65;++i) {
        box_touch+=sum[i];
        bad=bad || sum[i]>65.0;
    }
    sample.touch=sum[2]>0.01 || tray_touch>0.01 || box_touch>0.01;
    if(tray_touch<=0.1) sample.pull=0.0;
    sample.vertical=0.0;
    sample.held=0;
    for(int k=0;k<4;k+=2) {
        if(sum[7+k]>0.2 && sum[8+k]>0.2) {
            sample.held=1;
            auto* u=sum+65+4*k;
            double dot=u[0]*u[4]+u[1]*u[5]+u[2]*u[6];
            if(dot<-0.50*sum[7+k]*sum[8+k]) sample.vertical+=u[3]+u[7];
        }
    }
    bool short_ends=true;
    for(int k=0;k<4;++k) {
        double angle=state[wp::index(cfg.walls,k)];
        if(k<2 && !(angle>0.32 && angle<1.35)) short_ends=false;
        double diag=state[wp::index(cfg.diag,k)];
        bad=bad || angle < -0.025 || angle>1.75 || diag < -0.4 ||
            diag>3.141592653589793+0.05 || state[cfg.ten+wp::index(cfg.seam,k)]>0.003;
    }
    sample.pair=tray_touch>0.1 && short_ends &&
        ((panel[0]>0.15 && panel[5]>0.15) || (panel[1]>0.15 && panel[4]>0.15));
    for(int i=0;i<40;++i) {
        double x=state[wp::index(cfg.reserve_q,i)];
        if(x < -0.025 || x>1.75) bad=true;
    }
    for(int i=0;i<20;++i) {
        if(state[wp::index(cfg.face,i)]>cfg.face_stroke+0.0005 ||
           state[wp::index(cfg.lower,i)]>cfg.lower_stroke+0.0005) bad=true;
    }
    for(int i=0;i<12;++i)
        if(state[cfg.ten+wp::index(cfg.join,i)]>0.0025) bad=true;
    for(int i=0;i<26;++i)
        if(::fabs(double(state[wp::index(cfg.bend,i)]))>0.8) bad=true;

    // Identify the original loop rows by equality ID. The GPU reorders rows.
    unsigned long long frequencies=0;
    for(int i=0;i<50;++i) {
        int id=static_cast<int>(state[cfg.eqid+i]);
        if(id<0 || id>=18) { sample.numerical=1; continue; }
        frequencies+=1ull<<(2*id);
        double e=::fabs(double(state[cfg.eq+i]));
        if(id<6 && e>((id==2 || id==5)?0.015:0.001)) bad=true;
    }
    const unsigned long long expected=(1ull<<36)-1-(2ull<<4)-(2ull<<10);
    if(frequencies!=expected) sample.numerical=1;
    for(int hand=0;hand<2;++hand) {
        int b=wp::index(cfg.palms,hand);
        const auto* q=state+cfg.quat+4*b;
        const float wz[3]={
            2.f*(q[1]*q[3]+q[0]*q[2]),2.f*(q[2]*q[3]-q[0]*q[1]),
            1.f-2.f*(q[1]*q[1]+q[2]*q[2])};
        double length=0.0;
        for(int k=0;k<3;++k) {
            double x=double(state[cfg.pos+3*b+k]+wz[k]*static_cast<float>(cfg.tool))-wp::index(cfg.shoulders,hand,k);
            length+=x*x;
        }
        if(length>cfg.reach*cfg.reach) bad=true;
    }
    if(bad) sample.violation=1;
""")
def _contacts(
    cfg: Layout,
    meta: wp.array3d[int],
    record: wp.array3d[float],
    contacts: wp.array4d[float],
    capacity: int,
    samples: wp.array2d[Sample],
    loads: wp.array3d[wp.float64],
    w: int,
    j: int,
): ...


@wp.kernel(enable_backward=False)
def _gather(
    cfg: Layout,
    meta: wp.array3d[int],
    record: wp.array3d[float],
    contacts: wp.array4d[float],
    samples: wp.array2d[Sample],
    loads: wp.array3d[wp.float64],
):
    w, j = wp.tid()
    _contacts(cfg, meta, record, contacts, contacts.shape[2], samples, loads, w, j)


@wp.func_native(r"""
    auto& box=wp::index(boxes,w,i);
    const int b=wp::index(cfg.boxes,i);
    double support=1e30;
    for(int j=0;j<80;++j) {
        const auto* sum=&wp::index(loads,w,j,0);
        const auto* s=&wp::index(record,w,j,0);
        const auto* p=s+cfg.pos+3*b;
        const auto* q=s+cfg.quat+4*b;
        double floor_z=p[2]-0.5*(
            cfg.width*::fabs(double(2.f*(q[1]*q[3]-q[0]*q[2])))+
            cfg.depth*::fabs(double(2.f*(q[2]*q[3]+q[0]*q[1])))+
            cfg.height*::fabs(double(1.f-2.f*(q[1]*q[1]+q[2]*q[2]))));
        const double deck=sum[15+i];
        support=wp::min(support,deck);
        bool lifted=false;
        for(int h=0;h<2;++h) {
            const int k=20*h+i;
            const auto* first=sum+65+4*(4+k);
            const auto* other=first+4*10;
            double dot=first[0]*other[0]+first[1]*other[1]+first[2]*other[2];
            bool opposed=sum[25+k]>0.2 && sum[35+k]>0.2 &&
                dot < -0.72*sum[25+k]*sum[35+k];
            if(!opposed) box.in_transit[h]=0;
            // Transport must already have been witnessed before the overlap.
            if(box.in_transit[h] && deck>0.3*cfg.weight) box.deck_time[h]+=cfg.dt;
            else box.deck_time[h]=0.0;
            if(box.deck_time[h]>=0.008-1e-10) box.delivered=1;
            bool air=opposed && first[3]+other[3]>0.42*cfg.weight &&
                floor_z>cfg.tray_h+cfg.floor+0.002;
            if(air) {
                lifted=true;
                if(box.by_hand[h]==0.0) {
                    box.origin_x[h]=p[0];
                    box.origin_y[h]=p[1];
                }
                box.by_hand[h]+=cfg.dt;
                double dx=p[0]-box.origin_x[h],dy=p[1]-box.origin_y[h];
                if(box.by_hand[h]>0.16 && dx*dx+dy*dy>0.095*0.095) {
                    box.in_transit[h]=1;
                    box.carried=1;
                }
            } else box.by_hand[h]=0.0;
        }
        if(lifted) {box.lifted=1;box.delivered=0;}
    }
    box.supported=support>0.45*cfg.weight;

    // Relative bottom and rim clearances follow footprint.margins. Use the
    // maximum of lower-prism and chamfer extents after measured indentation.
    const auto* s=&wp::index(record,w,80,0);
    auto rotation=[&](int body,double* m) {
        const auto* q=s+cfg.quat+4*body;
        float w0=q[0],x=q[1],y=q[2],z=q[3];
        m[0]=1.f-2.f*(y*y+z*z);m[1]=2.f*(x*y-w0*z);m[2]=2.f*(x*z+w0*y);
        m[3]=2.f*(x*y+w0*z);m[4]=1.f-2.f*(x*x+z*z);m[5]=2.f*(y*z-w0*x);
        m[6]=2.f*(x*z-w0*y);m[7]=2.f*(y*z+w0*x);m[8]=1.f-2.f*(x*x+y*y);
    };
    double R[9],B[9],A[9];
    rotation(cfg.tray,R);
    rotation(b,B);
    const auto* p=s+cfg.pos+3*b;
    const auto* tray=s+cfg.pos+3*cfg.tray;
    for(int k=0;k<3;++k) {
        box.center[k]=0.0;
        for(int l=0;l<3;++l) {
            A[3*k+l]=R[k]*B[l]+R[k+3]*B[3+l]+R[k+6]*B[6+l];
            box.center[k]+=R[3*l+k]*(double(p[l])-tray[l]);
        }
    }
    double core=cfg.width*0.5-cfg.lower_stroke-0.0004;
    double hinge=(cfg.floor+cfg.board)*0.5+cfg.gusset;
    box.min_margin=1e30;
    box.clearance=1e30;
    for(int wall=0;wall<4;++wall) {
        double angle=s[wp::index(cfg.walls,wall)];
        double sn=::sin(angle), cs=::cos(angle);
        double offset=(wall<2?-cfg.gusset:cfg.gusset)-cfg.board*0.5;
        double radius=wall<2?cfg.radius_x:cfg.radius_y;
        double top=hinge+cfg.tray_h*sn+offset*cs;
        double sign=(wall%2)?-1.0:1.0;
        int axis=wall/2;
        double up=sign*A[3*axis+2]*sn-A[8]*cs;
        for(int corner=0;corner<4;++corner) {
            double side=cfg.width*0.5-s[wp::index(cfg.lower,2*i+corner/2)];
            double y=cfg.depth*((corner%2)?0.5:-0.5);
            for(int toe=0;toe<2;++toe) {
                double x=(corner<2?-1.0:1.0)*wp::max(core,side-(toe?0.0:cfg.toe_width));
                double z=toe?cfg.toe_height+0.00005:0.0;
                auto at=[&](int k) {
                    return box.center[k]-0.5*cfg.height*A[3*k+2]+
                        A[3*k+1]*y+A[3*k]*x+A[3*k+2]*z;
                };
                double vertical=at(2);
                double margin=(sign*at(axis)+radius)*sn-(vertical-hinge)*cs+offset;
                if(toe) {
                    double h=wp::max(0.0,top-vertical)/wp::max(0.1,A[8]);
                    margin=wp::min(margin,margin+up*h);
                }
                box.clearance=wp::min(box.clearance,vertical-0.5*cfg.floor);
                box.min_margin=wp::min(box.min_margin,margin);
            }
        }
    }
    const auto& v=wp::index(cvel,w,b);
    double angular=0.0,linear=0.0;
    for(int j=0;j<3;++j) {
        angular+=double(v[j])*v[j];
        linear+=double(v[3+j])*v[3+j];
    }
    bool calm=angular<0.09*0.09 && linear<0.018*0.018;
    bool inside=box.min_margin>=-0.0001 && ::fabs(box.clearance)<0.0015;
    bool aligned=A[8]>cfg.angle && ::fabs(A[0])>cfg.yaw;
    box.stock=B[8]>0.99 && ::fabs(double(p[2])-cfg.height*0.5)<0.002 && calm;
    box.seated=inside && aligned && box.supported && calm;
    box.packed=box.seated && box.carried && box.delivered;
""")
def _carton(
    cfg: Layout,
    record: wp.array3d[float],
    loads: wp.array3d[wp.float64],
    cvel: wp.array2d[wp.spatial_vector],
    boxes: wp.array2d[Carton],
    w: int,
    i: int,
): ...


@wp.kernel(enable_backward=False)
def _pack(
    cfg: Layout,
    record: wp.array3d[float],
    loads: wp.array3d[wp.float64],
    cvel: wp.array2d[wp.spatial_vector],
    boxes: wp.array2d[Carton],
):
    w, i = wp.tid()
    _carton(cfg, record, loads, cvel, boxes, w, i)


@wp.func_native(r"""
    auto& t=wp::index(trays,w);
    auto& out=wp::index(results,w);
    bool bad=false, numerical=false, touched=false, paper=false, unsupported=false;
    bool spilled=false;
    const auto* status=&wp::index(meta,w,80,0);
    if(status[0] || status[3]!=50 || (status[5]&3)) numerical=true;
    if(status[5]&4) bad=true;
    for(int j=0;j<80;++j) {
        const auto& sample=wp::index(samples,w,j);
        numerical=numerical || sample.numerical;
        bad=bad || sample.violation;
        touched=touched || sample.touch;
        paper=paper || sample.paper;
        unsupported=unsupported || sample.no_support;
        spilled=spilled || sample.ground;
        t.depth=wp::max(t.depth,sample.depth);
        const auto* state=&wp::index(record,w,j,0);
        const auto* p=state+cfg.pos+3*cfg.tray;
        const auto* q=state+cfg.quat+4*cfg.tray;
        float zz=1.f-2.f*(q[1]*q[1]+q[2]*q[2]);
        if(t.tray_peak_lift_s<0.01 && sample.pull>0.1 && zz>0.995 &&
           ::fabs(p[2]-cfg.deck_z)<0.017 && sample.support>0.1) {
            double dy=double(p[1]-state[cfg.tray_y]);
            t.draw_m+=dy;
            t.draw_work+=dy*sample.pull;
            t.draw_time+=cfg.dt;
            float gap=state[cfg.pos+3*wp::index(cfg.reserves,0)+1]-p[1];
            if(t.draw_m>0.05 && t.draw_work>0.0 && t.draw_time>0.15 &&
               gap>0.05 && p[1]-cfg.tray_x*0.5<cfg.table_edge-0.018) t.drawn=1;
        }
        if(sample.held) {
            if(t.tray_continuous_s==0) {t.from_x=p[0];t.from_y=p[1];}
            t.tray_continuous_s+=cfg.dt;
            bool raised=p[2]>wp::max(0.055,cfg.deck_z+0.037) && sample.support<0.01;
            if(raised && sample.vertical>0.4*cfg.tray_weight) {
                t.tray_lift_s+=cfg.dt;
                t.tray_peak_lift_s=wp::max(t.tray_peak_lift_s,t.tray_lift_s);
            } else t.tray_lift_s=0.0;
            double dx=p[0]-t.from_x,dy=p[1]-t.from_y;
            if(raised && dx*dx+dy*dy>0.14*0.14 && t.tray_continuous_s>0.18 &&
                t.tray_lift_s>0.12) t.tray_moved=1;
        } else { t.tray_continuous_s=0.0;t.tray_lift_s=0.0; }
        if(t.tray_moved && p[2]<0.015 && sample.pair) {
            t.pair_load_s+=cfg.dt;
            t.open_together=t.pair_load_s>=0.04-1e-10;
        }
    }

    const auto* s=&wp::index(record,w,80,0);
    const auto* p=s+cfg.pos+3*cfg.tray;
    const auto* q=s+cfg.quat+4*cfg.tray;
    const auto& v=wp::index(cvel,w,cfg.tray);
    double angular=0.0,linear=0.0;
    for(int k=0;k<3;++k) {
        angular+=double(v[k])*v[k];linear+=double(v[k+3])*v[k+3];
    }
    double center=::sqrt(double(p[0])*p[0]+double(p[1])*p[1]);
    float zz=1.f-2.f*(q[1]*q[1]+q[2]*q[2]),xx=1.f-2.f*(q[2]*q[2]+q[3]*q[3]);
    bool flat=zz>0.999 && ::fabs(double(p[2])-cfg.floor*0.5)<0.001 && center<0.12 &&
        ::fabs(double(xx))>::cos(0.26) && !unsupported &&
        angular<0.07*0.07 && linear<0.012*0.012;
    bool hands_off=!touched;
    for(int k=0;k<cfg.tray_dof;++k)
        if(::fabs(double(wp::index(vel,w,k)))>=0.055) hands_off=false;
    for(int h=0;h<2;++h) {
        const auto* hand=s+cfg.pos+3*wp::index(cfg.palms,h);
        double x=double(hand[0])-p[0],y=double(hand[1])-p[1];
        if(hand[2]<=cfg.height+0.058 && x*x+y*y<=0.32*0.32) hands_off=false;
    }
    double progress=0.0;
    bool opened=true;
    for(int k=0;k<4;++k) {
        double theta=s[wp::index(cfg.walls,k)];
        progress+=wp::min(1.0,wp::max(0.0,(theta-cfg.fold)/(cfg.opened-cfg.fold)));
        if(::fabs(theta-1.5707963267948966)>=cfg.open_tol) opened=false;
    }
    bool free_open=t.open_together && opened && flat && !touched && !paper;
    t.free_open_s=free_open?t.free_open_s+cfg.period:0.0;
    t.longest_free_open_s=wp::max(t.longest_free_open_s,t.free_open_s);
    bool setup=t.tray_moved && t.drawn && t.open_together && t.longest_free_open_s>=0.16-1e-10;
    bool clean=true;
    spilled=spilled || p[2]<-0.08;
    double sorted[10]={};
    int packed=0,lifts=0,carries=0;
    for(int i=0;i<10;++i) {
        const auto* reserve=s+cfg.pos+3*wp::index(cfg.reserves,i);
        double x=reserve[0]-cfg.feed_x,y=reserve[1]-cfg.feed_y;
        if(x*x+y*y>=0.06*0.06) bad=true;
        if(s[cfg.pos+3*wp::index(cfg.boxes,i)+2]<-0.05) spilled=true;
        const auto& b=wp::index(boxes,w,i);
        lifts+=b.lifted;
        carries+=b.carried;
        if(b.packed) {
            int j=packed++;
            while(j>0 && sorted[j-1]>b.center[0]) {
                sorted[j]=sorted[j-1];--j;
            }
            sorted[j]=b.center[0];
        } else if(!b.stock) clean=false;
    }
    if(numerical) wp::index(errors,w)|=1<<23;
    bool valid=!bad && wp::index(errors,w)==0;
    bool compact=packed>0 && sorted[0]-(cfg.width-cfg.tray_x+cfg.board)*0.5<=0.018;
    for(int k=1;k<packed;++k) if(sorted[k]-sorted[k-1]>cfg.width+0.017) compact=false;
    bool good=packed>=cfg.goal && opened && flat && hands_off && compact && clean &&
        setup && valid && !spilled;
    t.streak=good?t.streak+1:0;
    t.steps+=1;
    bool success=t.streak>=cfg.dwell;
    bool done=success || spilled || !valid;
    bool trunc=!done && t.steps>=cfg.horizon;

    double potential=0.7*t.tray_moved+0.65*t.open_together+0.45*(progress/4.0)+
        0.4*::exp(-10.0*center)+0.4*t.drawn+0.25*wp::min(1.0,wp::max(0.0,t.draw_m/0.08));
    double target=(wp::min(packed,cfg.slots-1)-(cfg.slots-1)*0.5)*cfg.slot;
    double distance=1e30;
    for(int i=0;i<10;++i) {
        const auto& b=wp::index(boxes,w,i);
        if(!b.packed) {
            double x=b.center[0]-target,y=b.center[1],z=b.center[2]-(cfg.height+cfg.floor)*0.5;
            distance=wp::min(distance,x*x+y*y+z*z);
        }
    }
    potential+=0.25*lifts+0.4*carries+1.8*packed+0.45*::exp(-6.0*::sqrt(distance))+
        0.35*t.streak*cfg.period/cfg.dwell_s;
    double effort=0.0;
    for(int k=0;k<14;++k) effort+=wp::min(1.0,::fabs(double(wp::index(actions,w,k))));
    double r=valid?potential-t.potential-0.00005*effort:-wp::max(t.net_progress,0.0)-3.0;
    t.net_progress+=r;
    t.potential=potential;
    if(success) r+=12.0;
    else if(done) r-=5.0;
    wp::index(reward,w)=static_cast<float>(r);
    wp::index(terminated,w)=done;
    wp::index(truncated,w)=trunc;
    wp::index(reset,w)=done||trunc;
    out.steps=t.steps;
    out.success=success;
    out.streak=t.streak;
    out.packed=packed;
    out.integrity=valid;
    out.spilled=spilled;
    out.setup=setup;
    out.flat=flat;
    out.opened=opened;
    out.hands_off=hands_off;
    out.depth=t.depth;
    out.potential=potential;
""")
def _task(
    cfg: Layout,
    meta: wp.array3d[int],
    record: wp.array3d[float],
    samples: wp.array2d[Sample],
    vel: wp.array2d[float],
    cvel: wp.array2d[wp.spatial_vector],
    actions: wp.array2d[float],
    trays: wp.array[Tray],
    boxes: wp.array2d[Carton],
    errors: wp.array[int],
    reward: wp.array[float],
    terminated: wp.array[bool],
    truncated: wp.array[bool],
    reset: wp.array[bool],
    results: wp.array[Outcome],
    w: int,
): ...


@wp.kernel(enable_backward=False)
def _finish(
    cfg: Layout,
    meta: wp.array3d[int],
    record: wp.array3d[float],
    samples: wp.array2d[Sample],
    vel: wp.array2d[float],
    cvel: wp.array2d[wp.spatial_vector],
    actions: wp.array2d[float],
    trays: wp.array[Tray],
    boxes: wp.array2d[Carton],
    errors: wp.array[int],
    reward: wp.array[float],
    terminated: wp.array[bool],
    truncated: wp.array[bool],
    reset: wp.array[bool],
    results: wp.array[Outcome],
):
    w = wp.tid()
    _task(
        cfg,
        meta,
        record,
        samples,
        vel,
        cvel,
        actions,
        trays,
        boxes,
        errors,
        reward,
        terminated,
        truncated,
        reset,
        results,
        w,
    )


@wp.kernel(enable_backward=False)
def _restore(
    mask: wp.array[bool],
    sources: wp.array[Tray],
    initial: wp.array2d[Carton],
    trays: wp.array[Tray],
    boxes: wp.array2d[Carton],
):
    w, i = wp.tid()
    if mask[w]:
        if i == 0:
            trays[w] = sources[w]
        boxes[w, i] = initial[w, i]


class DeviceScore:
    """One scoring state per world. Call restore() before reusing a terminal world."""

    def __init__(self, worlds):
        self.n = n = len(worlds)
        self.cfg = layout(worlds[0])
        if any(
            e.task != worlds[0].task
            or e.audit.initial_deck_z != worlds[0].audit.initial_deck_z
            for e in worlds
        ):
            raise ValueError("expected a shared model and settled stack height")
        trays, boxes = zip(*(history(e) for e in worlds), strict=True)
        self.init_trays = wp.array(list(trays), dtype=Tray)
        self.init_boxes = wp.array([x for g in boxes for x in g], dtype=Carton).reshape(
            (n, 10)
        )
        self.trays = wp.clone(self.init_trays)
        self.boxes = wp.clone(self.init_boxes)
        self.results = wp.empty(n, dtype=Outcome)
        self.loads = wp.empty((n, 80, LOADS), dtype=wp.float64)
        self.samples = wp.empty((n, 80), dtype=Sample)
        self.reward = wp.empty(n, dtype=float)
        self.terminated = wp.empty(n, dtype=bool)
        self.truncated = wp.empty(n, dtype=bool)
        self.mask = wp.empty(n, dtype=bool)

    def restore(self, mask):
        wp.launch(
            _restore,
            (self.n, 10),
            [mask, self.init_trays, self.init_boxes, self.trays, self.boxes],
        )

    def evaluate(self, recorder, velocity, cvel, actions, errors):
        self.loads.zero_()
        wp.launch(
            _gather,
            (self.n, 80),
            [
                self.cfg,
                recorder.stats,
                recorder.state,
                recorder.contacts,
                self.samples,
                self.loads,
            ],
            block_dim=32,
        )
        wp.launch(
            _pack,
            (self.n, 10),
            [self.cfg, recorder.state, self.loads, cvel, self.boxes],
            block_dim=32,
        )
        wp.launch(
            _finish,
            self.n,
            [
                self.cfg,
                recorder.stats,
                recorder.state,
                self.samples,
                velocity,
                cvel,
                actions,
                self.trays,
                self.boxes,
                errors,
                self.reward,
                self.terminated,
                self.truncated,
                self.mask,
                self.results,
            ],
            block_dim=32,
        )
