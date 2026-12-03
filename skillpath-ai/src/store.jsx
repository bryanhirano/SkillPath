import { configureStore } from "@reduxjs/toolkit";
import logger from "./middleware/logger";
import reducer from "./reducers";

export const store = configureStore({
	reducer: reducer,
	middleware: (getDefaultMiddleware) =>
		import.meta.env.DEV
			? getDefaultMiddleware().concat(logger)
			: getDefaultMiddleware(),
});
