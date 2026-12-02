/**
 * Full-page loading state, shared by the setup pages, the pathway and the
 * dashboard so moving between them looks like one loading step.
 */
const Loading = ({ title = "Loading…", detail }) => (
	<div className="loading" role="status" aria-live="polite">
		<svg className="loading-route" viewBox="0 0 120 24" aria-hidden="true">
			<path
				d="M4 12 H116"
				stroke="var(--slate)"
				strokeWidth="4"
				strokeLinecap="round"
			/>
			<path
				className="loading-dash"
				d="M4 12 H116"
				stroke="var(--apricot)"
				strokeWidth="4"
				strokeLinecap="round"
			/>
		</svg>
		<h2 className="loading-title">{title}</h2>
		{detail && <p className="muted">{detail}</p>}
	</div>
);

export default Loading;
