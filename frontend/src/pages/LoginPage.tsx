import React, { useEffect, useId, useMemo, useRef, useState } from 'react';
import { api } from '../lib/api';
import styles from './LoginPage.module.css';
import {
  CHECKING_MESSAGE,
  EMPTY_PASSWORD_MESSAGE,
  executeLoginAttempt,
  getPasswordVisibilityState,
  type LoginStatusKind,
} from './loginAuth';

interface LoginPageProps {
  onSuccess: (role: 'admin' | 'teacher') => void | Promise<void>;
  onViewPublic: () => void;
}

interface TickSpec {
  index: number;
  th: number;
  mj: boolean;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  lx: number;
  ly: number;
}

interface Mote {
  x: number;
  y: number;
  r: number;
  vy: number;
  vx: number;
  p: number;
}

/**
 * Normalize shortest angular distance in degrees.
 * Keeps login.html's `((a + 540) % 360) - 180` behavior verbatim.
 */
function nd(a: number): number {
  return ((a + 540) % 360) - 180;
}

/** Precompute dial ticks and major labels identical to login.html. */
function buildDialTicks(): TickSpec[] {
  const out: TickSpec[] = [];
  for (let i = 0; i < 120; i += 1) {
    const th = i * 3 - 180;
    const r = (th * Math.PI) / 180;
    const mj = i % 10 === 0;
    const R = 282;
    const L = mj ? 24 : 11;
    out.push({
      index: i,
      th,
      mj,
      x1: Math.sin(r) * (R - L),
      y1: -Math.cos(r) * (R - L),
      x2: Math.sin(r) * R,
      y2: -Math.cos(r) * R,
      lx: Math.sin(r) * 238,
      ly: -Math.cos(r) * 238 + 6,
    });
  }
  return out;
}

export function LoginPage({ onSuccess, onViewPublic }: LoginPageProps) {
  const uid = useId().replace(/:/g, '');
  const gsId = `cs-gs-${uid}`;
  const gbId = `cs-gb-${uid}`;
  const spId = `cs-sp-${uid}`;

  const [password, setPassword] = useState('');
  const [teacherName, setTeacherName] = useState('');
  const [loginMode, setLoginMode] = useState<'admin' | 'teacher'>('admin');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [statusMessage, setStatusMessage] = useState('');
  const [statusKind, setStatusKind] = useState<LoginStatusKind>('neutral');
  const [shaking, setShaking] = useState(false);

  const rootRef = useRef<HTMLDivElement>(null);
  const dialRef = useRef<HTMLDivElement>(null);
  const needleRef = useRef<SVGGElement>(null);
  const flyRef = useRef<SVGGElement>(null);
  const tickRefs = useRef<(SVGLineElement | null)[]>([]);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const tgtRef = useRef(0);
  const lastRef = useRef(0);
  const boostRef = useRef(0);
  const mountedRef = useRef(true);
  const pendingWaitTimerRef = useRef<number | null>(null);
  const shakeTimerRef = useRef<number | null>(null);
  const reduceMotionRef = useRef(false);

  const ticks = useMemo(() => buildDialTicks(), []);

  useEffect(() => {
    mountedRef.current = true;
    const prevTitle = document.title;
    document.title = 'ClassScheduler, admin login';
    return () => {
      mountedRef.current = false;
      document.title = prevTitle;
      if (pendingWaitTimerRef.current !== null) {
        window.clearTimeout(pendingWaitTimerRef.current);
        pendingWaitTimerRef.current = null;
      }
      if (shakeTimerRef.current !== null) {
        window.clearTimeout(shakeTimerRef.current);
        shakeTimerRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    const root = rootRef.current;
    const dial = dialRef.current;
    const needle = needleRef.current;
    const fly = flyRef.current;
    const cv = canvasRef.current;
    if (!root || !dial || !needle || !fly || !cv) return;

    const cx = cv.getContext('2d');
    if (!cx) return;

    const mql = window.matchMedia('(prefers-reduced-motion: reduce)');
    let reduce = mql.matches;
    reduceMotionRef.current = reduce;

    let W = 0;
    let H = 0;
    let mo: Mote[] = [];
    const cur = { x: 0, y: 0, tx: 0, ty: 0 };
    let ang = -50;
    let fa = 0;
    let fs = 0.3;
    let fsT = 0.3;
    const cen = { x: 0, y: 0 };
    let speed = 0;
    // Matches login.html's initial state variable setup cleanly.
    const pv = { x: 0, y: 0 };
    void pv;

    let rafId = 0;
    let disposed = false;

    const paint = (now: number) => {
      const dm = nd(tgtRef.current - ang);
      ang += dm * 0.09;
      needle.setAttribute('transform', `rotate(${ang})`);
      for (let i = 0; i < ticks.length; i += 1) {
        const el = tickRefs.current[i];
        if (!el) continue;
        const d = Math.abs(nd(ticks[i].th - ang));
        const o = 0.28 + 0.72 * Math.max(0, 1 - d / 26);
        el.setAttribute('stroke-opacity', o.toFixed(2));
        el.setAttribute('stroke', d < 7 ? '#BFF2D6' : '#fff');
      }
      fs += (fsT + boostRef.current - fs) * 0.05;
      fa += fs;
      fly.setAttribute('transform', `rotate(${fa})`);

      cx.clearRect(0, 0, W, H);
      for (let k = 0; k < mo.length; k += 1) {
        const m = mo[k];
        m.x += m.vx;
        m.y += m.vy;
        if (m.y < -4) {
          m.y = H + 4;
          m.x = Math.random() * W;
        }
        if (m.x < -4) m.x = W + 4;
        if (m.x > W + 4) m.x = -4;
        const dd = Math.hypot(m.x - cur.x, m.y - cur.y);
        const a =
          0.12 +
          0.2 * Math.sin(now / 900 + m.p) +
          (dd < 300 ? (1 - dd / 300) * 0.6 : 0);
        cx.fillStyle = `rgba(190,225,245,${Math.max(0, a).toFixed(3)})`;
        cx.beginPath();
        cx.arc(m.x, m.y, m.r, 0, 6.283);
        cx.fill();
      }
    };

    const size = () => {
      W = window.innerWidth;
      H = window.innerHeight;
      const d = Math.min(window.devicePixelRatio || 1, 2);
      cv.width = W * d;
      cv.height = H * d;
      cx.setTransform(d, 0, 0, d, 0, 0);
      cur.x = cur.tx = W * 0.62;
      cur.y = cur.ty = H * 0.45;
      mo = [];
      for (let k = 0; k < 90; k += 1) {
        mo.push({
          x: Math.random() * W,
          y: Math.random() * H,
          r: 0.6 + Math.random() * 1.4,
          vy: -(0.08 + Math.random() * 0.3),
          vx: (Math.random() - 0.5) * 0.15,
          p: Math.random() * 6.28,
        });
      }
      const b = dial.getBoundingClientRect();
      cen.x = b.left + b.width / 2;
      cen.y = b.top + b.height / 2;
      paint(0);
    };

    const loop = (now: number) => {
      if (disposed || reduce || document.hidden) {
        rafId = 0;
        return;
      }
      cur.x += (cur.tx - cur.x) * 0.12;
      cur.y += (cur.ty - cur.y) * 0.12;
      root.style.setProperty('--mx', `${cur.x}px`);
      root.style.setProperty('--my', `${cur.y}px`);
      root.style.setProperty('--px', `${(W / 2 - cur.x) * 0.03}px`);
      root.style.setProperty('--py', `${(H / 2 - cur.y) * 0.03}px`);
      if (now - lastRef.current > 3000) {
        tgtRef.current = 70 * Math.sin(now / 2600);
      }
      speed *= 0.9;
      fsT = 0.3 + Math.min(speed * 0.02, 1.6) + (document.activeElement === inputRef.current ? 0.7 : 0);
      paint(now);
      rafId = window.requestAnimationFrame(loop);
    };

    const startLoop = () => {
      if (!disposed && !reduce && !document.hidden && !rafId) {
        rafId = window.requestAnimationFrame(loop);
      }
    };

    const stopLoop = () => {
      if (rafId) {
        window.cancelAnimationFrame(rafId);
        rafId = 0;
      }
    };

    const handlePointerMove = (e: PointerEvent) => {
      cur.tx = e.clientX;
      cur.ty = e.clientY;
      lastRef.current = performance.now();
      speed += Math.hypot(e.movementX || 0, e.movementY || 0);
      tgtRef.current = (Math.atan2(e.clientX - cen.x, -(e.clientY - cen.y)) * 180) / Math.PI;
      if (reduce) {
        cur.x = e.clientX;
        cur.y = e.clientY;
        root.style.setProperty('--mx', `${e.clientX}px`);
        root.style.setProperty('--my', `${e.clientY}px`);
        paint(0);
      }
    };

    const handlePointerDown = (e: PointerEvent) => {
      if (e.pointerType !== 'touch') return;
      cur.tx = e.clientX;
      cur.ty = e.clientY;
      lastRef.current = performance.now();
      tgtRef.current = (Math.atan2(e.clientX - cen.x, -(e.clientY - cen.y)) * 180) / Math.PI;
      if (reduce) {
        cur.x = e.clientX;
        cur.y = e.clientY;
        root.style.setProperty('--mx', `${e.clientX}px`);
        root.style.setProperty('--my', `${e.clientY}px`);
        paint(0);
      }
    };

    const handleVisibilityChange = () => {
      if (document.hidden) {
        stopLoop();
      } else {
        startLoop();
      }
    };

    const handleMotionPreferenceChange = (e: MediaQueryListEvent) => {
      reduce = e.matches;
      reduceMotionRef.current = reduce;
      if (reduce) {
        stopLoop();
        paint(0);
      } else {
        startLoop();
      }
    };

    size();
    window.addEventListener('resize', size);
    window.addEventListener('pointermove', handlePointerMove, { passive: true });
    window.addEventListener('pointerdown', handlePointerDown, { passive: true });
    document.addEventListener('visibilitychange', handleVisibilityChange);
    mql.addEventListener('change', handleMotionPreferenceChange);
    startLoop();

    return () => {
      disposed = true;
      stopLoop();
      window.removeEventListener('resize', size);
      window.removeEventListener('pointermove', handlePointerMove);
      window.removeEventListener('pointerdown', handlePointerDown);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      mql.removeEventListener('change', handleMotionPreferenceChange);
    };
  }, [ticks]);

  const waitTimeout = (ms: number) =>
    new Promise<void>((resolve) => {
      pendingWaitTimerRef.current = window.setTimeout(() => {
        pendingWaitTimerRef.current = null;
        resolve();
      }, ms);
    });

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (submitting) return;

    if (!password) {
      setStatusKind('error');
      setStatusMessage(EMPTY_PASSWORD_MESSAGE);
      inputRef.current?.focus();
      return;
    }
    if (loginMode === 'teacher' && !teacherName.trim()) {
      setStatusKind('error');
      setStatusMessage('Enter your teacher name to continue.');
      return;
    }

    setSubmitting(true);
    const result = await executeLoginAttempt({
      password,
      loginRequest: (pw) =>
        loginMode === 'teacher' ? api.loginTeacher(teacherName.trim(), pw) : api.login(pw),
      onChecking: () => {
        setStatusKind('neutral');
        setStatusMessage(CHECKING_MESSAGE);
        lastRef.current = performance.now();
        tgtRef.current = 100;
        boostRef.current = 2.4;
      },
      onFailureEffect: () => {
        boostRef.current = 0;
        tgtRef.current = 0;
      },
      waitMs: waitTimeout,
    });

    if (!mountedRef.current) return;

    if (result.ok) {
      setPassword('');
      await onSuccess(loginMode);
      if (mountedRef.current) {
        setSubmitting(false);
      }
      return;
    }

    setSubmitting(false);
    setStatusKind(result.statusKind);
    setStatusMessage(result.message);
    if (result.shouldFocusPassword) {
      inputRef.current?.focus();
    }
    if (result.shouldShake && !reduceMotionRef.current) {
      if (shakeTimerRef.current !== null) {
        window.clearTimeout(shakeTimerRef.current);
      }
      setShaking(false);
      window.requestAnimationFrame(() => {
        if (!mountedRef.current) return;
        setShaking(true);
        shakeTimerRef.current = window.setTimeout(() => {
          shakeTimerRef.current = null;
          if (mountedRef.current) setShaking(false);
        }, 450);
      });
    }
  }

  const vis = getPasswordVisibilityState(showPassword);

  return (
    <div ref={rootRef} className={styles.root}>
      <div className={styles.sm} style={{ left: '-8vw', top: '6vh' }} />
      <div className={styles.sm} style={{ right: '-12vw', top: '30vh', animationDuration: '34s' }} />
      <div className={styles.sm} style={{ left: '20vw', bottom: '-14vh', animationDuration: '30s' }} />

      <div ref={dialRef} className={styles.dial}>
        <svg viewBox="-300 -300 600 600" role="img" aria-label="Large measuring dial with a needle">
          <circle r="292" fill="none" stroke="rgba(255,255,255,.12)" />
          <circle r="214" fill="none" stroke="rgba(255,255,255,.08)" />
          <g>
            {ticks.map((t, idx) => (
              <line
                key={t.index}
                ref={(el) => {
                  tickRefs.current[idx] = el;
                }}
                x1={t.x1}
                y1={t.y1}
                x2={t.x2}
                y2={t.y2}
                stroke="#fff"
                strokeWidth={t.mj ? 2.2 : 1.2}
                strokeOpacity={0.3}
              />
            ))}
          </g>
          <g fontFamily="Barlow Semi Condensed" fontSize="19" fill="#E7F1EB" textAnchor="middle">
            {ticks
              .filter((t) => t.mj)
              .map((t) => (
                <text key={t.index} x={t.lx} y={t.ly}>
                  {t.index}
                </text>
              ))}
          </g>
          <g ref={needleRef}>
            <path
              d="M0 -255L0 70"
              stroke="#fff"
              strokeWidth="5"
              strokeLinecap="round"
              style={{ filter: 'drop-shadow(0 0 7px rgba(142,209,174,.9))' }}
            />
            <path d="M0 -255L0 -120" stroke="#fff" strokeWidth="2.5" />
          </g>
          <circle r="15" fill="#DCE8EF" stroke="#5A6A78" strokeWidth="4" />
          <circle r="5" fill="#0E1B24" />
        </svg>
      </div>

      <svg className={styles.mach} viewBox="0 0 900 360" role="img" aria-label="Illustration of an industrial machine">
        <defs>
          <linearGradient id={gsId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#A5CADA" />
            <stop offset="1" stopColor="#3C6C80" />
          </linearGradient>
          <linearGradient id={gbId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#2E6A86" />
            <stop offset="1" stopColor="#16303F" />
          </linearGradient>
          <path id={spId} d="M0 -26V-72" stroke="#5E9DB5" strokeWidth="12" strokeLinecap="round" />
        </defs>
        <ellipse cx="450" cy="338" rx="440" ry="20" fill="#000" opacity=".5" />
        <rect x="260" y="212" width="520" height="14" rx="7" fill={`url(#${gsId})`} />
        <g transform="translate(470 208)">
          <g ref={flyRef}>
            <circle r="104" fill="none" stroke="#2E6178" strokeWidth="10" strokeDasharray="7 7" />
            <circle r="96" fill="#1B3B4D" stroke="#3F7A93" strokeWidth="5" />
            <circle r="76" fill="none" stroke="#2A566B" strokeWidth="5" />
            <use href={`#${spId}`} />
            <use href={`#${spId}`} transform="rotate(45)" />
            <use href={`#${spId}`} transform="rotate(90)" />
            <use href={`#${spId}`} transform="rotate(135)" />
            <use href={`#${spId}`} transform="rotate(180)" />
            <use href={`#${spId}`} transform="rotate(225)" />
            <use href={`#${spId}`} transform="rotate(270)" />
            <use href={`#${spId}`} transform="rotate(315)" />
            <circle r="26" fill="#2B5A70" stroke="#8FC1D4" strokeWidth="3" />
            <circle r="9" fill="#0E1B24" />
          </g>
        </g>
        <rect x="40" y="268" width="820" height="46" rx="6" fill={`url(#${gbId})`} />
        <rect x="40" y="268" width="820" height="4" fill="#5FA3BE" />
        <rect x="70" y="312" width="52" height="24" fill="#10202B" />
        <rect x="778" y="312" width="52" height="24" fill="#10202B" />
        <rect x="58" y="150" width="98" height="118" rx="6" fill="#20404F" stroke="#3B6A82" strokeWidth="2" />
        <rect x="70" y="164" width="74" height="36" rx="3" fill="#0B161E" />
        <path d="M78 190L92 178L104 184L120 170L134 176" fill="none" stroke="#6FD1C0" strokeWidth="2" />
        <circle cx="84" cy="224" r="7" fill="#4DB38A" />
        <circle cx="108" cy="224" r="7" fill="#CFE3EE" />
        <circle className={styles.bl} cx="132" cy="224" r="7" fill="#FF9F43" />
        <path d="M70 244H144M70 252H144" stroke="#16303F" strokeWidth="3" />
        <rect x="160" y="184" width="124" height="84" rx="8" fill="#2A5568" stroke="#4C86A0" strokeWidth="2" />
        <path d="M178 190V262M194 190V262M210 190V262M226 190V262M242 190V262M258 190V262" stroke="#17313F" strokeWidth="5" />
        <rect x="318" y="196" width="46" height="40" rx="6" fill="#E0922B" />
        <rect x="318" y="196" width="46" height="8" rx="4" fill="#F7B65C" />
        <rect x="590" y="194" width="106" height="44" rx="8" fill="#E0922B" />
        <rect x="590" y="194" width="106" height="9" rx="4" fill="#F7B65C" />
        <path d="M606 210V238M630 210V238M654 210V238" stroke="#B26F18" strokeWidth="3" />
        <rect x="696" y="170" width="132" height="98" rx="10" fill="#2A5568" stroke="#4C86A0" strokeWidth="2" />
        <path d="M714 176V262M732 176V262M750 176V262M768 176V262M786 176V262" stroke="#17313F" strokeWidth="5" />
        <rect x="826" y="192" width="38" height="54" rx="6" fill="#3E7186" />
        <circle cx="640" cy="150" r="26" fill="#1B3B4D" stroke="#3F7A93" strokeWidth="3" />
        <circle cx="640" cy="150" r="33" fill="none" stroke="#2E6178" strokeWidth="8" strokeDasharray="5 5" />
        <circle cx="640" cy="150" r="8" fill="#8FC1D4" />
        <rect x="724" y="104" width="16" height="68" fill="#8FA9B7" />
        <rect x="712" y="90" width="40" height="16" rx="4" fill="#E0922B" />
        <path d="M340 196V120M340 120H420" stroke="#E0922B" strokeWidth="8" strokeLinecap="round" fill="none" />
        <path d="M420 120L426 112L434 128L442 112L450 128L456 120" fill="none" stroke="#CFE3EE" strokeWidth="3" />
      </svg>

      <canvas ref={canvasRef} className={styles.canvas} />
      <div className={styles.fx} />

      <header className={styles.header}>
        <svg width="32" height="32" viewBox="0 0 34 34" aria-hidden="true">
          <circle cx="17" cy="17" r="15" fill="none" stroke="#8ED1AE" strokeWidth="3" />
          <circle cx="17" cy="17" r="7" fill="#2C8A5B" />
        </svg>
        ClassScheduler
      </header>

      <main className={`${styles.card} ${shaking ? styles.cardShake : ''}`}>
        <h1 className={styles.title}>Welcome back.</h1>
        <p className={styles.sub}>
          {loginMode === 'admin'
            ? 'Sign in to manage rooms, teachers, and timetables.'
            : 'Sign in to view your teaching week and request a schedule change.'}
        </p>
        <form onSubmit={handleSubmit} noValidate>
          {loginMode === 'teacher' && (
            <>
              <label className={styles.label} htmlFor="teacher-name">
                Teacher name
              </label>
              <div className={styles.field}>
                <input
                  id="teacher-name"
                  className={styles.input}
                  type="text"
                  autoComplete="username"
                  placeholder="Enter your teacher name"
                  value={teacherName}
                  onChange={(e) => setTeacherName(e.target.value)}
                />
              </div>
            </>
          )}
          <label className={styles.label} htmlFor="pw">
            Password
          </label>
          <div className={styles.field}>
            <input
              ref={inputRef}
              id="pw"
              className={styles.input}
              type={vis.inputType}
              autoComplete="current-password"
              placeholder={loginMode === 'admin' ? 'Enter the admin password' : 'Enter your teacher password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <button
              type="button"
              className={styles.show}
              aria-pressed={vis.ariaPressed}
              onClick={() => setShowPassword((prev) => !prev)}
            >
              {vis.buttonLabel}
            </button>
          </div>
          <button className={styles.go} type="submit" disabled={submitting}>
            Sign in
          </button>
          <div
            className={`${styles.st} ${statusKind === 'error' ? styles.er : ''}`}
            role="status"
            aria-live="polite"
          >
            {statusMessage}
          </div>
        </form>
        <button
          type="button"
          className={styles.alt}
          onClick={() => {
            setLoginMode((mode) => (mode === 'admin' ? 'teacher' : 'admin'));
            setPassword('');
            setStatusMessage('');
          }}
        >
          {loginMode === 'admin' ? 'Teacher sign in' : 'Administrator sign in'}
        </button>
        <a
          className={styles.alt}
          href="#view"
          onClick={(e) => {
            e.preventDefault();
            onViewPublic();
          }}
        >
          Student or staff? View the timetable
        </a>
      </main>
    </div>
  );
}
