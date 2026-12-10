import { profiledVendors } from '#lib/server/profiles.ts';

export const load = () => ({ vendors: profiledVendors() });
