import { useId } from "react";
import { Link } from "react-router-dom";
import { LEVEL_LABELS } from "../backend/skills.js";

/** The three setup steps shown at the top of the resume, skills and goal pages. */
const STEPS = [
	{ to: "/resume", label: "Your resume" },
	{ to: "/skills", label: "Check your skills" },
	{ to: "/goal", label: "Your goal" },
];

export const Stepper = ({ current }) => (
	<nav className="stepper" aria-label="Setup steps">
		<ol>
			{STEPS.map((step, i) => {
				const state = i < current ? "done" : i === current ? "current" : "todo";
				return (
					<li key={step.to} className={`stepper-step is-${state}`}>
						<Link
							to={step.to}
							aria-current={state === "current" ? "step" : undefined}
						>
							<span className="stepper-bar" aria-hidden="true" />
							<span className="stepper-label">
								{i + 1}. {step.label}
							</span>
						</Link>
					</li>
				);
			})}
		</ol>
	</nav>
);

/**
 * Five level buttons (1-5). Levels up to the current one are filled.
 * `onChange(level)` is called with the clicked level.
 */
/** Five numbered dots for picking a level: a group of real radio buttons, styled as dots. */
export const LevelDots = ({ level, onChange, disabled, name }) => {
	const group = useId(); // radio buttons in one group share a name
	return (
		<fieldset className="level-dots" disabled={disabled}>
			<legend className="visually-hidden">Your level in {name}</legend>
			{[1, 2, 3, 4, 5].map((n) => (
				<label
					key={n}
					title={LEVEL_LABELS[n]}
					className={`level-dot ${n <= level ? "is-on" : ""} ${n === level ? "is-current" : ""}`}
				>
					<input
						type="radio"
						className="visually-hidden"
						name={group}
						value={n}
						checked={level === n}
						onChange={() => onChange(n)}
					/>
					{n}
					<span className="visually-hidden">, {LEVEL_LABELS[n]}</span>
				</label>
			))}
		</fieldset>
	);
};

/**
 * A five-segment bar: your level filled, the rest up to `required` hatched
 * (still to learn), anything above empty.
 */
export const LevelBar = ({ current, required = 0, label }) => (
	<div
		className="level-bar"
		role="img"
		aria-label={
			label ??
			`${LEVEL_LABELS[current]} now${required > current ? `, ${LEVEL_LABELS[required]} needed` : ""}`
		}
	>
		{[1, 2, 3, 4, 5].map((n) => (
			<span
				key={n}
				className={`level-seg ${n <= current ? "is-have" : n <= required ? "is-need" : ""}`}
			/>
		))}
	</div>
);

export const Notice = ({ kind = "info", children }) => (
	<div
		className={`notice notice-${kind}`}
		role={kind === "error" ? "alert" : "status"}
	>
		{children}
	</div>
);

/** Small route-shaped logo used in the top bar and on the sign-in page. */
export const BrandMark = () => (
	<svg className="brand-mark" viewBox="0 0 32 32" aria-hidden="true">
		<rect width="32" height="32" rx="8" fill="var(--harbor)" />
		<path
			d="M8 24c3-1 4-5 7-8s6-3 9-8"
			fill="none"
			stroke="var(--apricot)"
			strokeWidth="3"
			strokeLinecap="round"
		/>
		<circle cx="8" cy="24" r="2.6" fill="var(--text)" />
		<rect x="21.5" y="5.5" width="5" height="5" rx="1" fill="var(--signal)" />
	</svg>
);

/**
 * The idea of the app in one picture: a winding route from where you are
 * today, past waypoints (the skills to learn), to the role you want.
 */
export const PathArt = () => (
	<svg
		className="path-art"
		viewBox="0 0 440 170"
		role="img"
		aria-label="A route from where you are today to your target role"
	>
		<path
			d="M24 140 C 90 130, 110 60, 170 62 S 250 130, 300 112 S 360 40, 410 34"
			fill="none"
			stroke="var(--slate)"
			strokeWidth="10"
			strokeLinecap="round"
		/>
		<path
			d="M24 140 C 90 130, 110 60, 170 62 S 250 130, 300 112 S 360 40, 410 34"
			fill="none"
			stroke="var(--apricot)"
			strokeWidth="3"
			strokeDasharray="2 9"
			strokeLinecap="round"
		/>
		<circle cx="24" cy="140" r="9" fill="var(--apricot)" />
		<rect x="162" y="54" width="16" height="16" rx="3" fill="var(--signal)" />
		<rect x="248" y="104" width="16" height="16" rx="3" fill="var(--signal)" />
		<rect x="332" y="68" width="16" height="16" rx="3" fill="var(--signal)" />
		<path
			d="M404 14 v38"
			stroke="var(--text)"
			strokeWidth="3"
			strokeLinecap="round"
		/>
		<path d="M406 15 l24 8 l-24 8 z" fill="var(--apricot)" />
		<text x="12" y="166" className="path-art-label">
			You today
		</text>
		<text x="396" y="24" className="path-art-label" textAnchor="end">
			Target role
		</text>
	</svg>
);
