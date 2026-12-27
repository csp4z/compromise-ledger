import { correctionsLog } from '#lib/server/gold.ts';

export const load = () => ({ log: correctionsLog() });
