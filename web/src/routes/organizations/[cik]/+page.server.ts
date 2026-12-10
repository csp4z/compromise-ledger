import { error } from '@sveltejs/kit';
import { organizationEntries, organizationProfile } from '#lib/server/profiles.ts';

export const entries = organizationEntries;

export const load = ({ params }: { params: { cik: string } }) => {
	const profile = organizationProfile(params.cik);
	if (!profile) error(404, 'No such organization');
	return profile;
};
