/** Line charts: pass rate over an ordered series (edit size, or runs over time), one line per target. */
import { useState } from "react";

import { pct } from "../format";
import { targetColor, targetLabel } from "../labels";
import type { Rate } from "../types";
import { ChartTable, Legend, ciLabel, rateLabel, useTip, useWidth } from "./common";

export interface LineSeries {
  target: string;
  values: (Rate | null)[];
}

interface Props {
  xLabels: string[];
  series: LineSeries[];
  caption: string;
  yLabel?: string;
  height?: number;
}

/** Length of one colour in a line that several series share. */
const DASH = 10;

export function LineChart({ xLabels, series, caption, yLabel = "Tests passed", height = 280 }: Props) {
  const [wrap, width] = useWidth<HTMLDivElement>(560);
  const { frame: tipFrame, show: showTip, hide: hideTip, node: tipNode } = useTip();
  const [hover, setHover] = useState<number | null>(null);
  const w = Math.max(280, width);
  // Labels at the line ends ("● GroundedAI (legacy) 73%", about 6.8 px per character) where they
  // leave most of the width to the lines, otherwise a legend above the plot.
  const longest = Math.max(0, ...series.map((s) => targetLabel(s.target).length + 7));
  const endLabels = 18 + longest * 6.8;
  const direct = endLabels <= w / 3;
  // Below the axis, only as many labels as fit side by side (about 6 px per character).
  const widest = 12 + 6 * Math.max(0, ...xLabels.map((l) => l.length));
  const margin = { top: 16, right: direct ? endLabels : Math.max(20, widest / 2), bottom: 34, left: 58 };
  const plotW = w - margin.left - margin.right;
  const every = Math.max(1, Math.ceil((widest * (xLabels.length - 1)) / plotW));
  const plotH = height - margin.top - margin.bottom;
  const x = (i: number) => margin.left + (xLabels.length <= 1 ? plotW / 2 : (i / (xLabels.length - 1)) * plotW);
  const y = (v: number) => margin.top + (1 - v) * plotH;
  const dot = (s: LineSeries, i: number) => {
    const v = s.values[i];
    return v && v.n ? y(v.rate ?? 0) : null;
  };

  /** Series with the same values lie on each other: how many share these points, and which one this is. */
  function shared(s: LineSeries, ...steps: number[]) {
    const row = (one: LineSeries) => steps.map((i) => Math.round(dot(one, i) ?? -1)).join();
    const same = series.filter((other) => row(other) === row(s));
    return { count: same.length, place: same.indexOf(s) };
  }

  function pick(clientX: number, box: DOMRect) {
    const px = clientX - box.left - margin.left;
    const step = xLabels.length <= 1 ? 0 : Math.round((px / plotW) * (xLabels.length - 1));
    return Math.min(xLabels.length - 1, Math.max(0, step));
  }

  function readout(i: number) {
    return (
      <>
        <div className="ds-tip-title">{xLabels[i]}</div>
        {series.map((s) => {
          const v = s.values[i];
          return (
            <div key={s.target} className="ds-tip-row">
              <span className="ds-tip-line" style={{ background: targetColor(s.target) }} aria-hidden="true" />
              <strong>{v && v.n ? pct(v.rate) : "–"}</strong>
              <span>
                {targetLabel(s.target)}
                {v && v.n ? ` · ${v.k}/${v.n} · ${ciLabel(v)}` : ""}
              </span>
            </div>
          );
        })}
      </>
    );
  }

  // End labels, nudged apart so they do not collide.
  const ends = series
    .map((s) => {
      const last = [...s.values].reverse().find((v) => v && v.n);
      return { target: s.target, y: last?.rate !== null && last ? y(last.rate ?? 0) : null, text: last ? pct(last.rate) : "" };
    })
    .filter((e): e is { target: string; y: number; text: string } => e.y !== null)
    .sort((a, b) => a.y - b.y);
  for (let i = 1; i < ends.length; i++) if (ends[i]!.y - ends[i - 1]!.y < 14) ends[i]!.y = ends[i - 1]!.y + 14;

  return (
    <div className="ds-chart-frame" ref={tipFrame}>
      {!direct && <Legend shape="line" items={series.map((s) => ({ label: targetLabel(s.target), color: targetColor(s.target) }))} />}
      <div ref={wrap}>
        <svg
          width={w}
          height={height}
          role="img"
          aria-label={caption}
          className="ds-svg"
          onMouseMove={(event) => {
            const i = pick(event.clientX, event.currentTarget.getBoundingClientRect());
            setHover(i);
            showTip(event, readout(i));
          }}
          onMouseLeave={() => {
            setHover(null);
            hideTip();
          }}
        >
          {[0, 0.25, 0.5, 0.75, 1].map((t) => (
            <g key={t}>
              <line x1={margin.left} x2={margin.left + plotW} y1={y(t)} y2={y(t)} className={t === 0 ? "ds-axis" : "ds-grid"} />
              <text x={margin.left - 8} y={y(t) + 4} className="ds-tick" textAnchor="end">
                {Math.round(t * 100)}%
              </text>
            </g>
          ))}
          {xLabels.map(
            (label, i) =>
              (xLabels.length - 1 - i) % every === 0 && (
                <text key={i} x={x(i)} y={height - 12} className="ds-tick" textAnchor="middle">
                  {label}
                </text>
              ),
          )}
          <text x={10} y={margin.top + plotH / 2} className="ds-axis-title" transform={`rotate(-90 10 ${margin.top + plotH / 2})`} textAnchor="middle">
            {yLabel}
          </text>
          {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={margin.top} y2={margin.top + plotH} className="ds-crosshair" />}
          {/* So that no series hides another, a shared line alternates the colours and a shared point shows rings. */}
          {series.map((s) => (
            <g key={s.target} stroke={targetColor(s.target)} strokeWidth={2}>
              {s.values.slice(1).map((_, i) => {
                const [from, to] = [dot(s, i), dot(s, i + 1)];
                if (from === null || to === null) return null;
                const { count, place } = shared(s, i, i + 1);
                const dashes = count > 1 ? { strokeDasharray: `${DASH} ${DASH * (count - 1)}`, strokeDashoffset: DASH * (count - place) } : {};
                return <line key={i} x1={x(i)} y1={from} x2={x(i + 1)} y2={to} {...dashes} />;
              })}
            </g>
          ))}
          {series.map((s) => (
            <g key={s.target} fill={targetColor(s.target)} stroke="var(--surface)">
              {s.values.map((_, i) => {
                const cy = dot(s, i);
                if (cy === null) return null;
                const { count, place } = shared(s, i);
                const radius = (hover === i ? 5 : 4) + 3 * (count - 1 - place);
                return <circle key={i} cx={x(i)} cy={cy} r={radius} strokeWidth={place > 0 ? 1 : 2} />;
              })}
            </g>
          ))}
          {direct &&
            ends.map((e) => (
              <text key={e.target} x={margin.left + plotW + 10} y={e.y + 4} className="ds-end-label">
                <tspan fill={targetColor(e.target)}>●</tspan> {targetLabel(e.target)} {e.text}
              </text>
            ))}
        </svg>
      </div>
      <ChartTable
        caption={caption}
        head={["Target", ...xLabels]}
        rows={series.map((s) => [targetLabel(s.target), ...s.values.map((v) => (v && v.n ? rateLabel(v) : "–"))])}
      />
      {tipNode}
    </div>
  );
}

/** Pass rate per edit family with 95% intervals, one dot per target. */
export function IntervalDots({
  rows,
  targets,
  caption,
}: {
  rows: { label: string; hint?: string; values: Record<string, Rate> }[];
  targets: string[];
  caption: string;
}) {
  const { frame: tipFrame, show: showTip, hide: hideTip, node: tipNode } = useTip();
  return (
    <div className="ds-chart-frame" ref={tipFrame}>
      {targets.length > 1 && <Legend shape="dot" items={targets.map((t) => ({ label: targetLabel(t), color: targetColor(t) }))} />}
      <div className="ds-intervals" role="group" aria-label={caption}>
        <div className="ds-interval-axis" aria-hidden="true">
          <span />
          <span className="ds-interval-scale">
            {[0, 25, 50, 75, 100].map((t) => (
              <span key={t} style={{ left: `${t}%` }}>
                {t}%
              </span>
            ))}
          </span>
        </div>
        {rows.map((row) => (
          <div key={row.label} className="ds-interval-row">
            <span className="ds-interval-label" title={row.hint}>
              {row.label}
            </span>
            <span className="ds-interval-track">
              {[25, 50, 75].map((t) => (
                <span key={t} className="ds-interval-grid" style={{ left: `${t}%` }} aria-hidden="true" />
              ))}
              {targets.map((target, ti) => {
                const rate = row.values[target];
                if (!rate || !rate.n || !rate.ci95) return null;
                const offset = targets.length > 1 ? (ti - (targets.length - 1) / 2) * 7 : 0;
                const content = (
                  <>
                    <div className="ds-tip-title">{row.label}</div>
                    <div className="ds-tip-row">
                      <span className="ds-tip-key" style={{ background: targetColor(target) }} aria-hidden="true" />
                      <strong>{pct(rate.rate)}</strong>
                      <span>
                        {targetLabel(target)} · {rate.k}/{rate.n}
                      </span>
                    </div>
                    <div className="ds-tip-note">{ciLabel(rate)}</div>
                  </>
                );
                return (
                  <span
                    key={target}
                    className="ds-interval"
                    role="img"
                    tabIndex={0}
                    aria-label={`${row.label}, ${targetLabel(target)}: ${rateLabel(rate)}, ${ciLabel(rate)}`}
                    style={{ top: `calc(50% + ${offset}px)` }}
                    onMouseMove={(event) => showTip(event, content)}
                    onMouseLeave={hideTip}
                    onFocus={(event) => showTip(event.currentTarget.getBoundingClientRect(), content)}
                    onBlur={hideTip}
                  >
                    <span
                      className="ds-interval-whisker"
                      style={{ left: `${rate.ci95[0] * 100}%`, width: `${(rate.ci95[1] - rate.ci95[0]) * 100}%`, background: targetColor(target) }}
                    />
                    <span className="ds-interval-dot" style={{ left: `${(rate.rate ?? 0) * 100}%`, background: targetColor(target) }} />
                  </span>
                );
              })}
            </span>
          </div>
        ))}
      </div>
      <ChartTable
        caption={caption}
        head={["Edit family", ...targets.map(targetLabel)]}
        rows={rows.map((r) => [r.label, ...targets.map((t) => (r.values[t] ? `${rateLabel(r.values[t])} ${ciLabel(r.values[t])}` : "–"))])}
      />
      {tipNode}
    </div>
  );
}
