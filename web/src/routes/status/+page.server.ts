import { manifest, sourceStatus } from '#lib/server/gold.ts';

export const load = () => {
	const about = new Map(manifest().sources.map((s) => [s.id, s]));
	return {
		sources: sourceStatus().map((row) => {
			const source = about.get(row.source_id);
			return {
				...row,
				// Descriptions read "Publisher and dataset: details". A source that has never been
				// downloaded isn't in the manifest yet.
				name: source?.description.split(':')[0]!.replace(/\.$/, '') ?? row.source_id,
				maxAgeHours: source?.max_age_hours ?? null
			};
		})
	};
};
