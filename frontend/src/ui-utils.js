export function splitEvents(buffer) {
  const normalized = buffer.replace(/\r\n/g, '\n');
  const chunks = normalized.split('\n\n');
  return {blocks: chunks.slice(0, -1), remainder: chunks.at(-1)};
}

export function parseEventBlock(block) {
  const lines = block.split('\n');
  const kind = lines.find(line => line.startsWith('event:'))?.slice(6).trim();
  const payload = lines.filter(line => line.startsWith('data:')).map(line => line.slice(5).trimStart()).join('\n');
  if (!kind || !payload) return {kind: null, data: null};
  return {kind, data: JSON.parse(payload)};
}

export function formatPrice(value) {
  return '₹' + new Intl.NumberFormat('en-IN', {maximumFractionDigits: 2}).format(Number(value) || 0);
}

export function restaurantSearchParams(filters) {
  return new URLSearchParams(Object.entries(filters).filter(([key, value]) => key === 'veg' ? value === true : value !== ''));
}

export function matchesRestaurant(restaurant, query) {
  return `${restaurant.name} ${restaurant.cuisine}`.toLowerCase().includes(query.trim().toLowerCase());
}

export function apiBaseUrl(configured, development, origin) {
  return configured || (development ? 'http://localhost:8000' : origin);
}

export function credentialsError(email, password) {
  const value = email.trim();
  if (!value || !/^[^\s@]+@[^\s@]+$/.test(value)) return 'Enter a valid email address.';
  if (value.length > 254) return 'Email address must be 254 characters or fewer.';
  if (password.length < 8) return 'Password must be at least 8 characters.';
  if (password.length > 128) return 'Password must be 128 characters or fewer.';
  return '';
}

export function signupProfileError(profile) {
  if (!profile.city.trim()) return 'Enter your city.';
  if (profile.city.trim().length > 100) return 'City must be 100 characters or fewer.';
  if (profile.address.trim().length > 500) return 'Address must be 500 characters or fewer.';
  if (!['veg', 'jain', 'eggetarian', 'nonveg'].includes(profile.diet)) return 'Choose your diet.';
  const allergens = profile.allergens.split(',').map(value => value.trim()).filter(Boolean);
  if (allergens.length > 30) return 'Enter no more than 30 allergens.';
  if (profile.budget === '' || !Number.isFinite(Number(profile.budget)) || Number(profile.budget) < 0 || Number(profile.budget) > 100000) return 'Enter a budget between ₹0 and ₹1,00,000.';
  return '';
}

export function signupProfilePayload(profile) {
  return {city:profile.city.trim(), address:profile.address.trim(), diet:profile.diet,
    allergens:profile.allergens.split(',').map(value => value.trim()).filter(Boolean), budget:Number(profile.budget)};
}

export function exceedsDefaultBudget(total, budget) {
  return Number.isFinite(total) && Number.isFinite(budget) && total > budget;
}
