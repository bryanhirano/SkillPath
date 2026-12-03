const logger = (store) => (next) => (action) => {
	if (import.meta.env.DEV) {
		console.debug(`[redux] ${action.type}`, action, store.getState());
	}
	return next(action);
};

export default logger;
