import { useEffect, useState } from "react";
import { useSelector } from "react-redux";
import { Link, useNavigate } from "react-router-dom";
import { selectTargetRole } from "../backend/firebase.jsx";
import {
	FORMAT_OPTIONS,
	loadSkillProfile,
	PACE_OPTIONS,
} from "../backend/skills.js";
import Loading from "./Loading.jsx";
import { Notice, Stepper } from "./ui.jsx";

/**
 * Step 3: choose a target role from the catalog and say how you like to
 * learn. "Build my pathway" runs select_target_role with the skills from
 * step 2 and opens the pathway.
 */

const DEFAULT_PREFS = {
	hoursPerWeek: 6,
	pace: "steady",
	formats: [],
	freeOnly: false,
	interests: [],
};

const toggle = (list, id) =>
	list.includes(id) ? list.filter((x) => x !== id) : [...list, id];

const GoalPage = () => {
	const uid = useSelector((state) => state.authedUser);
	const navigate = useNavigate();
	const [profile, setProfile] = useState(null);
	const [loadError, setLoadError] = useState("");
	const [roleId, setRoleId] = useState("");
	const [currentRole, setCurrentRole] = useState("");
	const [prefs, setPrefs] = useState(DEFAULT_PREFS);
	const [saving, setSaving] = useState(false);
	const [error, setError] = useState("");

	useEffect(() => {
		if (!uid) return;
		let cancelled = false;
		loadSkillProfile(uid)
			.then((data) => {
				if (cancelled) return;
				setProfile(data);
				const { savedTarget, latestAnalysis, roles } = data.catalog;
				if (
					savedTarget?.roleId &&
					roles.some((r) => r.id === savedTarget.roleId)
				) {
					setRoleId(savedTarget.roleId);
				}
				if (latestAnalysis?.currentRole)
					setCurrentRole(latestAnalysis.currentRole);
				const saved = latestAnalysis?.preferences;
				if (saved) {
					setPrefs({
						hoursPerWeek: saved.hoursPerWeek ?? DEFAULT_PREFS.hoursPerWeek,
						pace: saved.pace ?? DEFAULT_PREFS.pace,
						formats: saved.formats ?? [],
						freeOnly: Boolean(saved.freeOnly),
						interests: saved.interests ?? [],
					});
				}
			})
			.catch((err) => {
				if (!cancelled)
					setLoadError(err?.message || "The list of roles couldn't be loaded.");
			});
		return () => {
			cancelled = true;
		};
	}, [uid]);

	const set = (key, value) => setPrefs((p) => ({ ...p, [key]: value }));

	const submit = async (event) => {
		event.preventDefault();
		if (!roleId) {
			setError("Choose the role you want to move into.");
			return;
		}
		setSaving(true);
		setError("");
		try {
			const skills = profile.active.map(({ skillId, level }) => ({
				skillId,
				level,
			}));
			await selectTargetRole(
				roleId,
				skills,
				prefs,
				currentRole.trim() || undefined,
			);
			navigate("/training");
		} catch (err) {
			setError(err?.message || "Your pathway couldn't be built. Try again.");
			setSaving(false);
		}
	};

	if (loadError) {
		return (
			<div className="page page-narrow">
				<Stepper current={2} />
				<h1>Where do you want to go?</h1>
				<Notice kind="error">{loadError}</Notice>
			</div>
		);
	}
	if (!profile) return <Loading title="Loading roles…" />;
	if (saving) {
		return (
			<Loading
				title="Building your pathway…"
				detail="Comparing your skills with the role and ordering what to learn."
			/>
		);
	}

	const { roles, categories } = profile.catalog;

	return (
		<div className="page page-narrow">
			<Stepper current={2} />
			<h1>Where do you want to go?</h1>
			<p className="lead">
				Your pathway is built around the role you choose and the time you can
				give it.
			</p>

			{profile.active.length === 0 && (
				<Notice>
					You haven't listed any skills yet, so the pathway will start from the
					beginning. <Link to="/skills">Add your skills</Link>
				</Notice>
			)}

			<form onSubmit={submit} noValidate>
				<div className="field">
					<label htmlFor="current-role" className="label">
						Current role <span className="optional">(optional)</span>
					</label>
					<input
						id="current-role"
						className="input"
						maxLength={80}
						placeholder="For example, IT support specialist"
						value={currentRole}
						onChange={(e) => setCurrentRole(e.target.value)}
					/>
				</div>

				<fieldset className="field">
					<legend className="label">Target role</legend>
					<div className="role-grid">
						{roles.map((role) => (
							<label
								key={role.id}
								className={`role-card ${roleId === role.id ? "is-selected" : ""}`}
							>
								<input
									type="radio"
									name="target-role"
									value={role.id}
									checked={roleId === role.id}
									onChange={() => {
										setRoleId(role.id);
										setError("");
									}}
								/>
								<span className="role-title">{role.title}</span>
								<span className="role-meta">
									{role.requirementCount} skills, O*NET {role.onetCode}
								</span>
							</label>
						))}
					</div>
					<span className="hint">
						Requirements are based on O*NET occupation data.
					</span>
				</fieldset>

				<div className="field">
					<label htmlFor="hours" className="label">
						Time you can give each week
					</label>
					<div className="range-row">
						<input
							id="hours"
							type="range"
							className="range"
							min={1}
							max={40}
							step={1}
							value={prefs.hoursPerWeek}
							style={{ "--fill": `${((prefs.hoursPerWeek - 1) / 39) * 100}%` }}
							onChange={(e) => set("hoursPerWeek", Number(e.target.value))}
						/>
						<output htmlFor="hours" className="range-value">
							{prefs.hoursPerWeek} h / week
						</output>
					</div>
				</div>

				<fieldset className="field">
					<legend className="label">How quickly you learn new tools</legend>
					<div className="segmented">
						{PACE_OPTIONS.map((p) => (
							<label
								key={p.id}
								className={prefs.pace === p.id ? "is-selected" : ""}
							>
								<input
									type="radio"
									name="pace"
									value={p.id}
									checked={prefs.pace === p.id}
									onChange={() => set("pace", p.id)}
								/>
								{p.label}
							</label>
						))}
					</div>
				</fieldset>

				<fieldset className="field">
					<legend className="label">
						Areas you're curious about{" "}
						<span className="optional">(optional, moves these earlier)</span>
					</legend>
					<div className="chips">
						{Object.entries(categories).map(([id, label]) => (
							<label
								key={id}
								className={`chip ${prefs.interests.includes(id) ? "is-selected" : ""}`}
							>
								<input
									type="checkbox"
									checked={prefs.interests.includes(id)}
									onChange={() => set("interests", toggle(prefs.interests, id))}
								/>
								{label}
							</label>
						))}
					</div>
				</fieldset>

				<fieldset className="field">
					<legend className="label">
						Ways you like to learn <span className="optional">(optional)</span>
					</legend>
					<div className="chips">
						{FORMAT_OPTIONS.map((f) => (
							<label
								key={f.id}
								className={`chip ${prefs.formats.includes(f.id) ? "is-selected" : ""}`}
							>
								<input
									type="checkbox"
									checked={prefs.formats.includes(f.id)}
									onChange={() => set("formats", toggle(prefs.formats, f.id))}
								/>
								{f.label}
							</label>
						))}
						<label className={`chip ${prefs.freeOnly ? "is-selected" : ""}`}>
							<input
								type="checkbox"
								checked={prefs.freeOnly}
								onChange={() => set("freeOnly", !prefs.freeOnly)}
							/>
							Free resources only
						</label>
					</div>
				</fieldset>

				{error && <Notice kind="error">{error}</Notice>}

				<div className="actions">
					<button type="submit" className="btn btn-primary">
						Build my pathway
					</button>
					<Link to="/skills">Back to your skills</Link>
				</div>
			</form>
		</div>
	);
};

export default GoalPage;
