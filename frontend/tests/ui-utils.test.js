import test from 'node:test';
import assert from 'node:assert/strict';
import {splitEvents, parseEventBlock, formatPrice, restaurantSearchParams, matchesRestaurant, apiBaseUrl, exceedsDefaultBudget, credentialsError, signupProfileError, signupProfilePayload} from '../src/ui-utils.js';

test('stream events survive fragmented chunks and preserve the remainder', () => {
  const first = splitEvents('event: text\ndata: {"text":"Hello');
  assert.deepEqual(first.blocks, []);
  const second = splitEvents(first.remainder + '"}\n\nevent: tool\ndata: {"name":"view_cart"}\n\npartial');
  assert.equal(second.remainder, 'partial');
  assert.deepEqual(second.blocks.map(parseEventBlock), [
    {kind:'text', data:{text:'Hello'}}, {kind:'tool', data:{name:'view_cart'}},
  ]);
});

test('CRLF event streams and missing fields are handled', () => {
  const result = splitEvents('event: cart\r\ndata: {"items":[]}\r\n\r\n');
  assert.deepEqual(parseEventBlock(result.blocks[0]), {kind:'cart',data:{items:[]}});
  assert.deepEqual(parseEventBlock('event: ping'), {kind:null,data:null});
});

test('prices use Indian grouping and retain fractional amounts', () => {
  assert.equal(formatPrice(123456.5), '₹1,23,456.5');
  assert.equal(formatPrice(0), '₹0');
});

test('restaurant filters send only selected values and search names or cuisines', () => {
  const filters = {cuisine:'South Indian', max_price:'300', min_rating:'', max_eta:'', veg:true};
  const params = restaurantSearchParams(filters);
  assert.equal(params.get('veg'), 'true');
  assert.equal(params.get('max_price'), '300');
  assert.equal(params.has('min_rating'), false);
  assert.equal(restaurantSearchParams({...filters,veg:false}).has('veg'), false);
  const restaurant = {name:'Chaat Hub 1', cuisine:'South Indian'};
  assert.equal(matchesRestaurant(restaurant, '  CHAAT '), true);
  assert.equal(matchesRestaurant(restaurant, 'indian'), true);
  assert.equal(matchesRestaurant(restaurant, 'pizza'), false);
});

test('production uses the current origin unless an API URL is configured', () => {
  assert.equal(apiBaseUrl('', false, 'https://twiggy.example'), 'https://twiggy.example');
  assert.equal(apiBaseUrl('', true, 'http://localhost:5173'), 'http://localhost:8000');
  assert.equal(apiBaseUrl('https://api.example', false, 'https://twiggy.example'), 'https://api.example');
});

test('default-budget warning appears only above the saved amount', () => {
  assert.equal(exceedsDefaultBudget(572,500),true);
  assert.equal(exceedsDefaultBudget(500,500),false);
  assert.equal(exceedsDefaultBudget(100,undefined),false);
});

test('signup explains invalid email and password before sending a request', () => {
  assert.match(credentialsError('not-an-email', '12345678'), /valid email/);
  assert.match(credentialsError('user@example.test', 'short'), /at least 8/);
  assert.equal(credentialsError(' user@example.test ', 'a-long-password'), '');
});

test('signup requires a city, diet and valid budget and saves trimmed preferences', () => {
  const profile = {city:' Mumbai ',address:' 12 Main St ',diet:'jain',allergens:' peanuts, dairy, , ',budget:'450.5'};
  assert.equal(signupProfileError(profile), '');
  assert.deepEqual(signupProfilePayload(profile), {city:'Mumbai',address:'12 Main St',diet:'jain',allergens:['peanuts','dairy'],budget:450.5});
  assert.match(signupProfileError({...profile,city:'  '}), /city/);
  assert.match(signupProfileError({...profile,diet:''}), /diet/);
  assert.match(signupProfileError({...profile,budget:''}), /budget/);
  assert.match(signupProfileError({...profile,budget:'-1'}), /budget/);
  assert.equal(signupProfileError({...profile,budget:'0',address:'',allergens:''}), '');
});
