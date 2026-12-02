import { ref as dbRef, get, getDatabase } from "firebase/database";
import { useEffect, useState } from "react";
import { useSelector } from "react-redux";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { analyzeResume } from "../backend/resumeDashboard.js";
import Loading from "./Loading.jsx";
import { Notice, Stepper } from "./ui.jsx";

/**
 * Step 1: upload a PDF or Word file, or paste the resume as text.
 *
 * The resume is never stored. It goes straight to the get_resume_dashboard
 * Cloud Function inside the request (backend/resumeDashboard.js), which reads
 * it in memory and saves only the results: the skills found, the short lines
 * they were found in, education, and the file's name and length.
 *
 * Before reading for skills, the server checks that the document looks like
 * a resume (functions/skillpath/resume_check.py). A clear "not a resume"
 * comes back with reasons; the learner can pick another file or continue,
 * which sends the same document again, so it stays in memory until then.
 */

const MAX_FILE_BYTES = 5 * 1024 * 1024; // server rejects files of 5 MB or more
const MAX_TEXT_CHARS = 100_000; // server limit for pasted resumes
const MIN_TEXT_CHARS = 50;
const ACCEPT =
	".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document";

const isNotResume = (err) => err?.details?.reason === "not_a_resume";

/** Shown instead of the form when the document doesn't look like a resume. */
const NotAResume = ({ reasons, onContinue, onChooseAnother }) => (
	<div className="page page-narrow">
		<Stepper current={0} />
		<h1>This doesn't look like a resume</h1>
		<p className="lead">
			We checked your document before reading it for skills and found that:
		</p>
		<ul>
			{reasons.map((r) => (
				<li key={r}>{r}</li>
			))}
		</ul>
		<p className="muted">
			If it is your resume, for example because you're just starting out or it
			uses an unusual layout, you can continue and check the skills we find.
		</p>
		<div className="actions">
			<button
				type="button"
				className="btn btn-primary"
				onClick={onChooseAnother}
			>
				Use a different file
			</button>
			<button type="button" className="btn btn-outline" onClick={onContinue}>
				It's my resume, continue
			</button>
		</div>
	</div>
);

const formatSize = (bytes) =>
	bytes < 1024 * 1024
		? `${Math.max(1, Math.round(bytes / 1024))} KB`
		: `${(bytes / (1024 * 1024)).toFixed(1)} MB`;

// Returns an error message, or "" if the file is acceptable.
const validateFile = (file) => {
	if (!file) return "Choose a file to upload.";
	const name = file.name.toLowerCase();
	if (!name.endsWith(".pdf") && !name.endsWith(".docx")) {
		return "Upload a PDF or Word (.docx) file. Older .doc files aren't supported.";
	}
	if (file.size >= MAX_FILE_BYTES) {
		return `That file is ${formatSize(file.size)}. Resumes must be smaller than 5 MB.`;
	}
	if (file.size === 0) return "That file is empty.";
	return "";
};

const ResumeUpload = () => {
	const uid = useSelector((state) => state.authedUser);
	const navigate = useNavigate();
	// The dashboard's "Replace resume" button deletes the old results first,
	// then opens this page with { replaced: true }.
	const replaced = useLocation().state?.replaced === true;

	const [mode, setMode] = useState("file"); // "file" | "text"
	const [file, setFile] = useState(null);
	const [dragging, setDragging] = useState(false);
	const [text, setText] = useState("");
	const [current, setCurrent] = useState(null); // file name of the saved results
	const [reading, setReading] = useState(false);
	const [notResume, setNotResume] = useState(null); // reasons, when the check failed
	const [error, setError] = useState("");

	// Say whether results from an earlier resume are saved.
	useEffect(() => {
		if (!uid) return;
		let cancelled = false;
		get(dbRef(getDatabase(), `users/${uid}/resumeAnalysis/source/fileName`))
			.then((snap) => {
				if (!cancelled && snap.val()) setCurrent(snap.val());
			})
			.catch(() => {
				/* nothing saved, or not readable: start empty */
			});
		return () => {
			cancelled = true;
		};
	}, [uid]);

	const pickFile = (picked) => {
		setError(picked ? validateFile(picked) : "");
		setFile(picked ?? null);
	};

	const handleDrop = (event) => {
		event.preventDefault();
		setDragging(false);
		if (!reading) pickFile(event.dataTransfer.files?.[0]);
	};

	/** Send the resume to be read; on success the skills page shows what was found. */
	const read = async ({ acceptNonResume = false } = {}) => {
		const resume = mode === "file" ? { file } : { text: text.trim() };
		setReading(true);
		setError("");
		setNotResume(null);
		try {
			await analyzeResume(resume, { acceptNonResume });
			navigate("/skills");
		} catch (err) {
			if (isNotResume(err)) setNotResume(err.details.reasons ?? []);
			else setError(err?.message || "Your resume wasn't read. Try again.");
			setReading(false);
		}
	};

	const handleSubmit = (event) => {
		event.preventDefault();
		if (reading) return;
		if (mode === "file") {
			const problem = validateFile(file);
			if (problem) {
				setError(problem);
				return;
			}
		} else if (text.trim().length < MIN_TEXT_CHARS) {
			setError("Paste your full resume, at least a few lines.");
			return;
		}
		read();
	};

	const chooseAnother = () => {
		setNotResume(null);
		setFile(null);
		setText("");
	};

	const switchMode = (next) => {
		setMode(next);
		setError("");
	};

	const fileProblem = mode === "file" && file ? validateFile(file) : "";
	const canSubmit =
		!reading &&
		(mode === "file"
			? Boolean(file) && !fileProblem
			: text.trim().length >= MIN_TEXT_CHARS);

	if (reading) {
		return (
			<Loading
				title="Reading your resume…"
				detail="Finding your skills can take up to a minute the first time."
			/>
		);
	}

	if (notResume) {
		return (
			<NotAResume
				reasons={notResume}
				onContinue={() => read({ acceptNonResume: true })}
				onChooseAnother={chooseAnother}
			/>
		);
	}

	return (
		<div className="page page-narrow">
			<Stepper current={0} />
			<h1>Start with your resume</h1>
			<p className="lead">
				We read it once to find your skills and estimate your level in each.
				Your file isn't saved: we keep only the skills we find and the lines we
				found them in.
			</p>

			{replaced && (
				<Notice>
					Your previous results were deleted. Add your new resume.
				</Notice>
			)}
			{!replaced && current && (
				<Notice>
					You already have skills saved from <strong>{current}</strong>. Reading
					a new resume replaces them.{" "}
					<Link to="/skills">Keep them and check your skills</Link>
				</Notice>
			)}

			<form onSubmit={handleSubmit}>
				{mode === "file" ? (
					<>
						<label
							htmlFor="resume-file"
							className={`dropzone ${dragging ? "is-dragging" : ""} ${file ? "has-file" : ""}`}
							onDragOver={(e) => {
								e.preventDefault();
								setDragging(true);
							}}
							onDragLeave={() => setDragging(false)}
							onDrop={handleDrop}
						>
							{file ? (
								<>
									<span className="dropzone-title">{file.name}</span>
									<span className="dropzone-hint">
										{formatSize(file.size)}. Choose a different file
									</span>
								</>
							) : (
								<>
									<span className="dropzone-title">
										Drop your resume here, or choose a file
									</span>
									<span className="dropzone-hint">
										PDF or Word (.docx), up to 5 MB
									</span>
								</>
							)}
						</label>
						<input
							id="resume-file"
							type="file"
							accept={ACCEPT}
							className="visually-hidden"
							disabled={reading}
							onChange={(e) => {
								pickFile(e.target.files?.[0]);
								e.target.value = ""; // allow re-picking the same file
							}}
						/>
						<p className="hint">
							A scanned PDF (a photo of paper) has no text to read. If yours is
							one, paste the text instead.
						</p>
					</>
				) : (
					<div className="field">
						<label htmlFor="resume-text" className="label">
							Resume text
						</label>
						<textarea
							id="resume-text"
							className="textarea"
							maxLength={MAX_TEXT_CHARS}
							placeholder="Paste your resume or a summary of your experience"
							value={text}
							onChange={(e) => setText(e.target.value)}
							disabled={reading}
						/>
						<span className="hint">
							{text.length.toLocaleString()} of{" "}
							{MAX_TEXT_CHARS.toLocaleString()} characters.
						</span>
					</div>
				)}

				{error && <Notice kind="error">{error}</Notice>}

				<div className="actions">
					{(mode === "text" || file) && (
						<button
							type="submit"
							className="btn btn-primary"
							disabled={!canSubmit}
						>
							Find my skills
						</button>
					)}
					{mode === "file" ? (
						<button
							type="button"
							className={file ? "link-button" : "btn btn-outline"}
							onClick={() => switchMode("text")}
							disabled={reading}
						>
							Paste text instead
						</button>
					) : (
						<button
							type="button"
							className="link-button"
							onClick={() => switchMode("file")}
							disabled={reading}
						>
							Upload a file instead
						</button>
					)}
					<Link to="/skills">Skip and add skills by hand</Link>
				</div>
			</form>
		</div>
	);
};

export default ResumeUpload;
