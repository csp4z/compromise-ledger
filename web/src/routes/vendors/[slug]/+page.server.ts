import { error } from '@sveltejs/kit';
import { vendorEntries, vendorProfile } from '#lib/server/profiles.ts';

export const entries = vendorEntries;

export const load = ({ params }: { params: { slug: string } }) => {
	const profile = vendorProfile(params.slug);
	if (!profile) error(404, 'No such vendor');
	return profile;
};
