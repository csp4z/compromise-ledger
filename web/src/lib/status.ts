// What a source's latest runs mean for a reader: is its data current, and if not, why?
import type { SourceStatus } from '#lib/types.ts';

export type State = 'current' | 'partial' | 'failed' | 'stale' | 'none';

const HOUR = 3_600_000;

/** Hours from `iso` to `now` (both UTC), never negative: a visitor's clock may run behind. */
export const hoursSince = (iso: string, now: number) =>
	Math.max(0, (now - Date.parse(iso)) / HOUR);

export const ago = (iso: string, now: number) => {
	const hours = hoursSince(iso, now);
	if (hours < 1) return 'less than an hour ago';
	const [n, unit] = hours < 48 ? [Math.floor(hours), 'hour'] : [Math.floor(hours / 24), 'day'];
	return `${n} ${unit}${n === 1 ? '' : 's'} ago`;
};

/**
 * Follows the health checks (checks.py): a source is stale once its last good crawl is older
 * than its limit. Stale outranks a failed attempt, because the published data is then old.
 */
export function stateOf(row: SourceStatus, maxAgeHours: number | null, now: number): State {
	if (!row.last_good_crawl_at || !row.last_good_parse_at) return 'none';
	if (maxAgeHours !== null && hoursSince(row.last_good_crawl_at, now) > maxAgeHours) return 'stale';
	const failed = (status: string | null) => status === 'failed' || status === 'empty';
	if (failed(row.last_crawl_status) || failed(row.last_parse_status)) return 'failed';
	return row.last_crawl_status === 'partial' ? 'partial' : 'current';
}

/** One sentence on what went wrong, or null if nothing did. Never the error itself. */
export function problemOf(row: SourceStatus): string | null {
	if (row.last_crawl_status === 'failed') return 'The latest download failed.';
	if (row.last_crawl_status === 'empty') return 'The latest download returned nothing.';
	if (row.last_parse_status === 'failed') return 'The latest download could not be read.';
	if (row.last_parse_status === 'empty') return 'The latest download held no records.';
	if (row.last_crawl_status === 'partial') return 'Some items were skipped and keep their earlier data.';
	return null;
}
