import express from 'express';
import cors from 'cors';
import crypto from 'crypto';
import path from 'path';
import {fileURLToPath} from 'url';

const __dirname=path.dirname(fileURLToPath(import.meta.url));
const app=express(); app.use(cors()); app.use(express.json()); app.use(express.static(path.join(__dirname,'public')));
const users=new Map(), tokens=new Map(), carts=new Map(), orders=new Map(), confirmations=new Map();
const restaurants=[
 {id:'r1',name:'Meghana\'s Kitchen',city:'Bengaluru',cuisine:'South Indian',rating:4.7,open:true,distance:2.1,description:'Homestyle food, warm service.',dishes:[
  {id:'d1',name:'Paneer Pepper Fry',price:240,veg:true,jain:false,spice:'spicy',allergens:['dairy'],prep:18},
  {id:'d2',name:'Masala Dosa',price:140,veg:true,jain:true,spice:'medium',allergens:[],prep:15},
  {id:'d3',name:'Chicken Biryani',price:290,veg:false,jain:false,spice:'medium',allergens:[],prep:24}]},
 {id:'r2',name:'Green Leaf',city:'Bengaluru',cuisine:'North Indian',rating:4.5,open:true,distance:3.4,description:'Vegetarian kitchen. Peanut-free recipes.',dishes:[
  {id:'d4',name:'Dal Tadka',price:190,veg:true,jain:true,spice:'mild',allergens:[],prep:16},
  {id:'d5',name:'Kaju Paneer',price:280,veg:true,jain:false,spice:'medium',allergens:['nuts','dairy'],prep:20}]},
 {id:'r3',name:'Coastal Curry House',city:'Bengaluru',cuisine:'Seafood',rating:4.3,open:false,distance:4.2,description:'Closed for maintenance.',dishes:[{id:'d6',name:'Fish Curry',price:320,veg:false,jain:false,spice:'spicy',allergens:['fish'],prep:25}]}
];
const auth=(req,res,next)=>{const t=(req.headers.authorization||'').replace('Bearer ',''); const u=tokens.get(t); if(!u)return res.status(401).json({error:'Unauthorized'}); req.user=u; next()};
const profile=(body)=>({diet:body.diet||'veg',allergens:body.allergens||[],city:body.city||'Bengaluru',budget:Number(body.budget||500),address:body.address||''});
function eta(r,d){return d.prep+Math.ceil(r.distance*4)}
function safeDish(u,r,d){return r.open&&d.veg=== (u.diet==='veg'||u.diet==='jain') && !(u.diet==='jain'&&!d.jain) && !d.allergens.some(a=>u.allergens.includes(a));}
function getCart(u){if(!carts.has(u.id))carts.set(u.id,[]);return carts.get(u.id)}
app.post('/api/eval/token',(req,res)=>{const id=crypto.randomUUID(); const u={id,profile:profile(req.body)}; users.set(id,u); const token=crypto.randomUUID();tokens.set(token,u);res.json({token})});
app.post('/api/signup',(req,res)=>{const id=crypto.randomUUID();const u={id,email:req.body.email,profile:profile(req.body)};users.set(id,u);const token=crypto.randomUUID();tokens.set(token,u);res.json({token,user:u})});
app.post('/api/login',(req,res)=>{const u=[...users.values()].find(x=>x.email===req.body.email);if(!u)return res.status(401).json({error:'Invalid login'});const token=crypto.randomUUID();tokens.set(token,u);res.json({token,user:u})});
app.get('/api/me',auth,(req,res)=>res.json(req.user));
app.get('/api/restaurants',auth,(req,res)=>{let out=restaurants.filter(r=>(!req.query.city||r.city===req.query.city)&&(!req.query.cuisine||r.cuisine.toLowerCase().includes(req.query.cuisine.toLowerCase())));res.json(out.map(r=>({...r,dishes:undefined,eta:Math.min(...r.dishes.map(d=>eta(r,d)))})))});
app.get('/api/restaurants/:id/menu',auth,(req,res)=>{const r=restaurants.find(x=>x.id===req.params.id);if(!r)return res.sendStatus(404);res.json({...r,dishes:r.dishes.map(d=>({...d,eta:eta(r,d),eligible:safeDish(req.user.profile,r,d)}))})});
app.get('/api/cart',auth,(req,res)=>res.json({items:getCart(req.user),total:getCart(req.user).reduce((s,x)=>s+x.price*x.qty,0)}));
app.post('/api/cart',auth,(req,res)=>{const r=restaurants.find(x=>x.id===req.body.restaurantId),d=r?.dishes.find(x=>x.id===req.body.dishId);if(!r||!d)return res.sendStatus(404);if(!safeDish(req.user.profile,r,d))return res.status(422).json({error:'Dish violates diet, allergen, or restaurant availability'});const c=getCart(req.user);const old=c.find(x=>x.dishId===d.id);if(old)old.qty+=Number(req.body.qty||1);else c.push({restaurantId:r.id,restaurant:r.name,dishId:d.id,name:d.name,price:d.price,qty:Number(req.body.qty||1)});res.json({items:c,total:c.reduce((s,x)=>s+x.price*x.qty,0)});});
app.post('/api/order/preview',auth,(req,res)=>{const c=getCart(req.user),total=c.reduce((s,x)=>s+x.price*x.qty,0);if(!c.length)return res.status(422).json({error:'Cart is empty'});if(total>2000)return res.status(422).json({error:'Budget confirmation required above ₹2,000'});const id=crypto.randomUUID();confirmations.set(id,{user:req.user.id,cart:JSON.stringify(c),expires:Date.now()+5*60e3});res.json({confirmationId:id,items:c,total,expiresInSeconds:300});});
app.post('/api/order/place',auth,(req,res)=>{const p=confirmations.get(req.body.confirmationId);if(!p||p.user!==req.user.id||p.expires<Date.now()||p.cart!==JSON.stringify(getCart(req.user)))return res.status(422).json({error:'Valid unexpired confirmation required'});const id=crypto.randomUUID();const o={id,user:req.user.id,items:getCart(req.user),status:'PLACED',createdAt:new Date().toISOString()};orders.set(id,o);carts.set(req.user.id,[]);confirmations.delete(req.body.confirmationId);res.json(o)});
app.get('/api/orders/:id',auth,(req,res)=>{const o=orders.get(req.params.id);if(!o||o.user!==req.user.id)return res.sendStatus(404);const age=(Date.now()-Date.parse(o.createdAt))/1000;const states=['PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED'];o.status=states[Math.min(4,Math.floor(age/10))];res.json(o)});
app.post('/api/mcp',auth,(req,res)=>res.status(400).json({error:'Use Streamable HTTP MCP at /mcp'}));
app.get('/health',(req,res)=>res.json({ok:true}));
app.get('*',(req,res)=>res.sendFile(path.join(__dirname,'public','index.html')));
app.listen(process.env.PORT||3000,()=>console.log('Twiggy Genie listening on '+(process.env.PORT||3000)));
