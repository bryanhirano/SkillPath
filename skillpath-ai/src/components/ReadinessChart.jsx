/**
 * Projected readiness: a step line that rises as each pathway step is
 * finished. `projection` is [{ week, readiness }] from pathway.py (week 0 is
 * today); `milestones` are the phase ends, drawn as waypoints.
 */

const W = 560;
const H = 260;
const PAD = { left: 46, right: 18, top: 16, bottom: 36 };

const niceTicks = (total) => {
	if (total <= 0) return [0];
	const step = total <= 12 ? 2 : total <= 30 ? 5 : total <= 60 ? 10 : 20;
	const ticks = [0];
	for (let w = step; w < total - step / 2; w += step) ticks.push(w);
	ticks.push(total);
	return ticks;
};

const ReadinessChart = ({ projection, milestones = [], totalWeeks }) => {
	const total = Math.max(totalWeeks || 0, projection.at(-1)?.week || 0, 1);
	const x = (week) => PAD.left + (week / total) * (W - PAD.left - PAD.right);
	const y = (pct) => PAD.top + (1 - pct / 100) * (H - PAD.top - PAD.bottom);

	// Step-after line: flat while a step is in progress, rising when it ends.
	let line = `M ${x(0)} ${y(projection[0]?.readiness ?? 0)}`;
	for (let i = 1; i < projection.length; i += 1) {
		line += ` H ${x(projection[i].week)} V ${y(projection[i].readiness)}`;
	}
	const area = `${line} V ${y(0)} H ${x(0)} Z`;
	const start = projection[0]?.readiness ?? 0;
	const end = projection.at(-1)?.readiness ?? start;

	return (
		<svg
			className="readiness-chart"
			viewBox={`0 0 ${W} ${H}`}
			role="img"
			aria-label={`Readiness rises from ${Math.round(start)}% today to ${Math.round(end)}% by week ${total}.`}
		>
			<defs>
				<linearGradient id="readiness-fill" x1="0" x2="0" y1="0" y2="1">
					<stop offset="0%" stopColor="#fda481" stopOpacity="0.28" />
					<stop offset="100%" stopColor="#fda481" stopOpacity="0" />
				</linearGradient>
			</defs>
			{[0, 50, 100].map((pct) => (
				<g key={pct}>
					<line
						className="chart-grid"
						x1={PAD.left}
						x2={W - PAD.right}
						y1={y(pct)}
						y2={y(pct)}
					/>
					<text
						className="chart-axis"
						x={PAD.left - 10}
						y={y(pct) + 4}
						textAnchor="end"
					>
						{pct}%
					</text>
				</g>
			))}
			{niceTicks(total).map((week) => (
				<text
					key={week}
					className="chart-axis"
					x={x(week)}
					y={H - 10}
					textAnchor="middle"
				>
					{week === 0 ? "Now" : `Wk ${week}`}
				</text>
			))}
			<path className="chart-area" d={area} />
			<path className="chart-line" d={line} />
			{milestones.map((m) => (
				<rect
					key={m.title}
					className="chart-waypoint"
					x={x(m.week) - 6}
					y={y(m.readiness) - 6}
					width={12}
					height={12}
					rx={2}
				>
					<title>
						{m.title}: {Math.round(m.readiness)}% by week {m.week}
					</title>
				</rect>
			))}
			<circle className="chart-start" cx={x(0)} cy={y(start)} r={6} />
		</svg>
	);
};

export default ReadinessChart;
