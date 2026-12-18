import html as htmllib
import json
import os
import re

import requests
from flask import Flask, jsonify, render_template, request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static")
)

# ============================================================
# OLLAMA (used only for the short brand copy, so it stays fast)
# ============================================================
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
MODEL_NAME = os.getenv("P2W_MODEL", "qwen2.5-coder:1.5b")
USE_LLM = os.getenv("P2W_USE_LLM", "1") == "1"


# ============================================================
# 1. WEBSITE-TYPE DETECTION (word-boundary scoring)
# ============================================================
RULES = {
    "hotel": ["hotel", "resort", "villa", "homestay", "room booking", "lodge", "guest house", "stay"],
    "travel": ["travel", "tour", "tours", "tourism", "trip", "vacation", "holiday", "tour package", "travel agency", "destination"],
    "ecommerce": ["ecommerce", "e-commerce", "online store", "shop", "store", "fashion", "boutique", "clothing", "shopping", "products"],
    "restaurant": ["restaurant", "cafe", "café", "food", "pizza", "bakery", "dining", "menu", "coffee", "biryani", "kitchen", "dhaba"],
    "education": ["school", "college", "university", "education", "course", "courses", "academy", "student", "learning", "coaching", "institute", "tuition"],
    "fitness": ["gym", "fitness", "workout", "yoga", "zumba", "crossfit", "personal trainer", "sports training"],
    "healthcare": ["hospital", "clinic", "health", "healthcare", "doctor", "medical", "dental", "dentist", "appointment", "diagnostic"],
    "technology": ["technology", "tech", "software", "saas", "startup", "ai", "platform", "cybersecurity", "robotics", "app", "gaming"],
    "portfolio": ["portfolio", "resume", "developer", "designer", "freelancer", "freelance", "photographer", "personal website"],
}


STRONG = {"portfolio", "resume", "ecommerce", "e-commerce", "online store", "saas", "hotel", "resort", "restaurant",
          "clinic", "hospital", "gym", "travel agency", "tour package", "academy", "startup", "bakery", "cafe", "café"}


def detect_site_mode(prompt):
    text = re.sub(r"\s+", " ", (prompt or "").lower()).strip()

    # Restaurant prompts stay reservation-first unless the user explicitly asks
    # for online ordering/cart/checkout.
    restaurant_signal = any(x in text for x in ("restaurant", "cafe", "café", "bistro", "fine dining", "bakery", "dhaba"))
    explicit_ordering = any(x in text for x in ("online ordering", "order online", "food delivery", "delivery order", "add to cart", "shopping cart", "checkout", "buy now"))
    if restaurant_signal and not explicit_ordering:
        return "restaurant"

    scores = {}
    for mode, words in RULES.items():
        score = 0
        for w in words:
            if re.search(r"(?<![a-z])" + re.escape(w) + r"(?:s|es)?(?![a-z])", text):
                score += 5 if w in STRONG else (3 if " " in w else 2)
        if score:
            scores[mode] = score
    if not scores:
        return "general"
    best = max(scores.values())
    for mode in RULES:  # priority = dict order on ties
        if scores.get(mode) == best:
            return mode
    return "general"


# ============================================================
# 2. CONTENT: one rich blueprint per website type
# ============================================================
def I(n, d, p, e, c="", r=0, t="", u="", f=None):
    return dict(n=n, d=d, p=p, e=e, c=c, r=r, t=t, u=u, f=f or [])


def R(n, r, t):
    return dict(n=n, r=r, t=t)


M = {}

M["restaurant"] = dict(
    label="Restaurant", name="Saffron Table", font="Playfair Display", hue=12, emoji="🍛",
    p="#9b2335", a="#e0a030", bg="#fff9f0", alt="#fbefdc", ink="#2b1810", card="#ffffff", mut="#7a6458", line="#eadccb",
    hero="linear-gradient(135deg,#6e1020,#c4502c 62%,#e0a030)", dark=0,
    kind="reserve", btn="Reserve a table", cart=0, tax=0, pre="RSV", nid="menu",
    nav=[("Menu", "menu"), ("Reserve", "reserve"), ("Why us", "about"), ("Reviews", "reviews"), ("Contact", "contact")],
    navcta=("Reserve a table", "book:reserve"),
    title="Flavours worth coming back for",
    sub="Slow-cooked recipes, fresh ingredients and warm hospitality. Explore the menu and reserve your table for a memorable evening.",
    c1=("View menu", "#menu"), c2=("Reserve a table", "book:reserve"),
    stats=[("4.8★", "average rating"), ("30 min", "delivery time"), ("60+", "dishes")],
    art=[("⏱", "Hot in 30 min", "Delivered to your door"), ("⭐", "4.8 rating", "2,400+ happy guests")],
    ih="Our menu", ip="Cooked fresh to order. Add dishes to your cart and check out in under a minute.",
    cats=["Starters", "Mains", "Breads", "Desserts", "Drinks"],
    items=[
        I("Paneer Tikka", "Charred cottage cheese with mint chutney", 320, "🧆", "Starters", 4.7, "Bestseller"),
        I("Chicken 65", "Crisp, curry-leaf tossed Chennai style", 340, "🍗", "Starters", 4.6),
        I("Hyderabadi Chicken Biryani", "Dum-cooked basmati with raita", 380, "🍛", "Mains", 4.9, "Chef's pick"),
        I("Dal Makhani", "Black lentils simmered overnight", 260, "🥘", "Mains", 4.8),
        I("Masala Dosa", "Crisp crepe, potato masala, sambar", 150, "🥞", "Mains", 4.7),
        I("Butter Naan", "Tandoor-baked and brushed with butter", 60, "🫓", "Breads", 4.6),
        I("Gulab Jamun", "Warm milk dumplings in rose syrup", 120, "🍮", "Desserts", 4.8),
        I("Filter Coffee", "Strong South Indian decoction", 70, "☕", "Drinks", 4.9),
        I("Mango Lassi", "Thick, chilled, cardamom finish", 110, "🥭", "Drinks", 4.7),
    ],
    feat_h="Why guests love {n}",
    feat=[("🌿", "Fresh daily", "Vegetables and spices sourced every morning from local farms."),
          ("👨‍🍳", "Family recipes", "Dishes cooked the way our grandmothers made them."),
          ("🕯️", "Warm hospitality", "Thoughtful service and a relaxed dining experience."),
          ("🎉", "Great for groups", "Private tables for birthdays and family dinners.")],
    cta=dict(h="Planning a special evening?", p="Reserve your table in 30 seconds. We will confirm by SMS and email.", b="Reserve a table", a="book:reserve", id="reserve"),
    faq=[("Do you offer online ordering?", "This website is focused on table reservations. Call the restaurant for takeaway or delivery availability."),
         ("Do you have vegetarian options?", "Over half our menu is vegetarian, and every dish is labelled."),
         ("Can I reserve for a large group?", "Yes. Reserve online for up to 8 guests, or call us for bigger parties.")],
    reviews=[R("Ananya Rao", 5, "The biryani was the best I have had in the city. Delivery was early and still hot."),
             R("Rohit Deshpande", 5, "Great ambience and very attentive service. The dal makhani is a must."),
             R("Meera Iyer", 4, "Loved the dosa and filter coffee. Gets busy on weekends, so reserve ahead.")],
    hours="Open daily · 11:00 am – 11:00 pm",
)

M["ecommerce"] = dict(
    label="E-Commerce", name="Urban Loom", font="Montserrat", hue=345, emoji="🛍️",
    p="#d6285a", a="#f59e0b", bg="#ffffff", alt="#fff1f4", ink="#1f2330", card="#ffffff", mut="#6b7280", line="#f0e1e6",
    hero="linear-gradient(135deg,#a8123e,#e8456f 60%,#f59e0b)", dark=0,
    kind="order", btn="Add to cart", cart=1, tax=12, pre="URB", nid="shop",
    nav=[("Shop", "shop"), ("Why us", "about"), ("Reviews", "reviews"), ("FAQ", "faq"), ("Contact", "contact")],
    navcta=("Shop now", "#shop"),
    title="Everyday style, made to last",
    sub="Handpicked ethnic and casual wear, crafted by Indian weavers and designers. Free shipping above ₹1,499.",
    c1=("Shop now", "#shop"), c2=("Why shop with us", "#about"),
    stats=[("50k+", "happy customers"), ("7 days", "easy returns"), ("4.7★", "product rating")],
    art=[("🚚", "Free shipping", "On orders above ₹1,499"), ("↩️", "Easy returns", "7-day no-questions policy")],
    ih="New arrivals", ip="Add your favourites to the cart and check out securely.",
    cats=["Women", "Men", "Accessories"],
    items=[
        I("Handloom Cotton Saree", "Soft, breathable, with zari border", 2499, "🥻", "Women", 4.8, "New"),
        I("Linen Kurta Set", "Relaxed fit, perfect for summer", 1899, "👘", "Women", 4.6),
        I("Silk Scarf", "Hand-printed, 100% mulberry silk", 699, "🧣", "Women", 4.7),
        I("Slim-fit Denim Jacket", "Stretch denim with brass buttons", 2199, "🧥", "Men", 4.5, "Bestseller"),
        I("Leather Sneakers", "Cushioned sole, all-day comfort", 3299, "👟", "Men", 4.8),
        I("Classic Wrist Watch", "Steel case, sapphire-coated glass", 2799, "⌚", "Accessories", 4.7),
        I("Canvas Tote Bag", "Roomy, washable, reinforced straps", 799, "👜", "Accessories", 4.6),
        I("Aviator Sunglasses", "UV400 polarised lenses", 1299, "🕶️", "Accessories", 4.5),
    ],
    feat_h="Shop with confidence",
    feat=[("🚚", "Free shipping", "Free delivery on orders above ₹1,499."),
          ("↩️", "7-day returns", "Not the right fit? Return it, no questions asked."),
          ("🔒", "Secure payments", "UPI, cards and cash on delivery supported."),
          ("🧵", "Quality checked", "Every piece is inspected before it ships.")],
    cta=None,
    faq=[("How long does delivery take?", "Metro cities in 2–3 days, the rest of India in 4–6 days."),
         ("What is your return policy?", "Returns are free within 7 days of delivery for unused items with tags."),
         ("Is cash on delivery available?", "Yes, on orders up to ₹10,000.")],
    reviews=[R("Priya Nair", 5, "The saree fabric is gorgeous and exactly like the photos. Arrived in two days."),
             R("Karthik S", 4, "Sneakers are very comfortable. Sizing runs a little small, so order a size up."),
             R("Sneha Kulkarni", 5, "Smooth checkout and a lovely tote bag. Will shop again.")],
    hours="Support: Mon–Sat · 9:00 am – 8:00 pm",
)

M["hotel"] = dict(
    label="Hotel", name="The Serene Palace", font="Cormorant Garamond", hue=150, emoji="🏨",
    p="#1f4d3a", a="#c9a227", bg="#faf7f0", alt="#f1ebdc", ink="#22301f", card="#ffffff", mut="#6b7766", line="#e4dcc8",
    hero="linear-gradient(135deg,#143527,#2f6b52 60%,#c9a227)", dark=0,
    kind="room", btn="Book this room", cart=0, tax=12, pre="HTL", nid="rooms",
    nav=[("Rooms", "rooms"), ("Amenities", "about"), ("Reviews", "reviews"), ("FAQ", "faq"), ("Contact", "contact")],
    navcta=("Book a room", "#rooms"),
    title="A quiet luxury stay, designed around you",
    sub="Spacious rooms, a spa, an infinity pool and fine dining. Book directly with us for the best rate and free breakfast.",
    c1=("Book a room", "#rooms"), c2=("See amenities", "#about"),
    stats=[("4.9★", "guest rating"), ("120", "rooms and suites"), ("Free", "breakfast on direct bookings")],
    art=[("🛎️", "24/7 concierge", "Always at your service"), ("🏊", "Infinity pool", "Open 6 am – 10 pm")],
    ih="Rooms and suites", ip="Choose your room, pick your dates and book directly. No middlemen, no hidden fees.",
    cats=[],
    items=[
        I("Deluxe Room", "28 m², king bed, garden view", 4500, "🛏️", "", 4.7, "", "/night"),
        I("Premier Room", "34 m², balcony, work desk", 6200, "🌇", "", 4.8, "", "/night"),
        I("Family Suite", "52 m², two bedrooms, lounge", 7900, "👨‍👩‍👧", "", 4.8, "", "/night"),
        I("Executive Suite", "60 m², living room, bathtub", 9800, "🛁", "", 4.9, "Most booked", "/night"),
        I("Garden Cottage", "Private cottage with a sit-out", 5600, "🌿", "", 4.7, "", "/night"),
        I("Royal Villa", "Private pool, butler and dining", 18500, "🏰", "", 5.0, "Luxury", "/night"),
    ],
    feat_h="Everything for a perfect stay",
    feat=[("🏊", "Infinity pool", "Heated pool with a view of the hills."),
          ("💆", "Ayurvedic spa", "Massages and wellness rituals by trained therapists."),
          ("🍽️", "Fine dining", "Regional and global cuisine, cooked fresh."),
          ("🚐", "Airport transfers", "Chauffeured pick-up and drop on request.")],
    cta=None,
    faq=[("What are check-in and check-out times?", "Check-in is from 2:00 pm and check-out is by 11:00 am."),
         ("Is breakfast included?", "Yes, complimentary breakfast on all direct bookings."),
         ("Can I cancel my booking?", "Free cancellation up to 48 hours before check-in.")],
    reviews=[R("Vikram Shetty", 5, "Spotless rooms, lovely staff and the best breakfast spread. Perfect weekend stay."),
             R("Divya Menon", 5, "The spa was the highlight. Our villa felt private and truly luxurious."),
             R("Arjun Patil", 4, "Great location and service. Booking directly was quick and cheaper.")],
    hours="Front desk open 24 hours",
)

M["travel"] = dict(
    label="Travel", name="Wanderly Holidays", font="Nunito", hue=190, emoji="✈️",
    p="#0a7f9c", a="#f97316", bg="#f2fbfb", alt="#e0f4f6", ink="#10343a", card="#ffffff", mut="#587378", line="#cfe8ea",
    hero="linear-gradient(135deg,#065a73,#12a6a0 60%,#f97316)", dark=0,
    kind="package", btn="Book this package", cart=0, tax=5, pre="TRP", nid="packages",
    nav=[("Packages", "packages"), ("Why us", "about"), ("Reviews", "reviews"), ("FAQ", "faq"), ("Contact", "contact")],
    navcta=("Book a package", "#packages"),
    title="Your next adventure starts here",
    sub="Hand-crafted holidays across India with stays, transfers and local guides included. Prices are per person.",
    c1=("Book a package", "#packages"), c2=("Why travel with us", "#about"),
    stats=[("15k+", "happy travellers"), ("40+", "destinations"), ("4.8★", "trip rating")],
    art=[("🧭", "Local guides", "On every trip"), ("🌅", "Best-price promise", "No hidden costs")],
    ih="Popular holiday packages", ip="Everything is included: stay, breakfast, sightseeing and transfers.",
    cats=[],
    items=[
        I("Goa Beach Escape", "4 days / 3 nights · beach resort stay", 14999, "🏖️", "", 4.7, "Bestseller", "/person"),
        I("Kerala Backwaters", "5 days / 4 nights · houseboat night", 22500, "🛶", "", 4.9, "", "/person"),
        I("Manali Snow Adventure", "5 days / 4 nights · Solang Valley", 18900, "🏔️", "", 4.6, "", "/person"),
        I("Rajasthan Royal Trail", "6 days / 5 nights · forts and palaces", 26800, "🏰", "", 4.8, "", "/person"),
        I("Andaman Island Getaway", "6 days / 5 nights · scuba included", 34500, "🐠", "", 4.9, "Top rated", "/person"),
        I("Ladakh Expedition", "7 days / 6 nights · Pangong and Nubra", 39900, "🏍️", "", 4.8, "", "/person"),
    ],
    feat_h="Why travel with {n}",
    feat=[("🧭", "Expert local guides", "Insider access and stories you will not find online."),
          ("🏨", "Handpicked stays", "Every hotel is inspected and rated by our team."),
          ("💳", "Flexible payments", "Pay online by UPI or card, with free date changes."),
          ("🛟", "24/7 support", "Real people on call throughout your trip.")],
    cta=None,
    faq=[("What is included in the price?", "Stay, daily breakfast, sightseeing, transfers and a trip manager."),
         ("Can I change my travel date?", "Yes, once for free up to 15 days before departure."),
         ("Are flights included?", "Flights are optional. We can add them for you on request.")],
    reviews=[R("Neha Gupta", 5, "Kerala was magical. The houseboat night alone was worth the trip."),
             R("Siddharth Rao", 5, "Everything was perfectly organised, even the Pangong sunrise stop."),
             R("Pooja Hegde", 4, "Good value and a great guide in Goa. Would book again.")],
    hours="Travel desk · Mon–Sat · 9:30 am – 7:30 pm",
)

M["education"] = dict(
    label="Education", name="BrightPath Academy", font="Lato", hue=222, emoji="🎓",
    p="#2457d6", a="#f59e0b", bg="#f7f9ff", alt="#e9eefc", ink="#16223f", card="#ffffff", mut="#5a6785", line="#dbe3f7",
    hero="linear-gradient(135deg,#1a3fa8,#5b47d6 62%,#f59e0b)", dark=0,
    kind="course", btn="Enroll now", cart=0, tax=18, pre="ENR", nid="courses",
    nav=[("Courses", "courses"), ("Why us", "about"), ("Reviews", "reviews"), ("FAQ", "faq"), ("Contact", "contact")],
    navcta=("Enroll now", "#courses"),
    title="Learn skills that get you hired",
    sub="Live classes, real projects and placement support from working industry mentors. New batches start every month.",
    c1=("Explore courses", "#courses"), c2=("Why BrightPath", "#about"),
    stats=[("12,000+", "students trained"), ("85%", "placement rate"), ("4.8★", "course rating")],
    art=[("💼", "Placement support", "300+ hiring partners"), ("🧑‍🏫", "Live mentors", "Doubt sessions daily")],
    ih="Popular courses", ip="Pick a course, choose your batch and enroll online.",
    cats=[],
    items=[
        I("Full-Stack Web Development", "6 months · HTML, React, Node, databases", 24999, "💻", "", 4.8, "Bestseller", "/course"),
        I("Data Science with Python", "6 months · ML, statistics, projects", 29999, "📊", "", 4.7, "", "/course"),
        I("UI/UX Design", "4 months · Figma and portfolio", 17999, "🎨", "", 4.8, "", "/course"),
        I("Digital Marketing", "3 months · SEO, ads, analytics", 14999, "📣", "", 4.6, "", "/course"),
        I("Spoken English and Communication", "2 months · fluency and confidence", 6999, "🗣️", "", 4.7, "", "/course"),
        I("Aptitude and Interview Prep", "6 weeks · placement readiness", 4999, "🧠", "", 4.8, "New", "/course"),
    ],
    feat_h="A better way to learn",
    feat=[("🎥", "Live and recorded", "Attend live or catch up on recordings anytime."),
          ("🛠️", "Project based", "Build a portfolio with real, reviewable projects."),
          ("🧑‍🏫", "Industry mentors", "Learn from people who do this work every day."),
          ("💼", "Career support", "Resume reviews, mock interviews and referrals.")],
    cta=None,
    faq=[("Do I need prior experience?", "No. Beginner batches start with fundamentals."),
         ("Are classes live?", "Yes, evenings or weekends, with recordings for every session."),
         ("Is there an EMI option?", "Yes, no-cost EMI is available on courses above ₹10,000.")],
    reviews=[R("Harsha Vardhan", 5, "I joined as a fresher and got placed in four months. The mentors really care."),
             R("Lakshmi Prasad", 5, "The projects made all the difference in my interviews."),
             R("Imran Khan", 4, "Great content and doubt support. Weekend batch suits working people.")],
    hours="Counselling desk · Mon–Sat · 9:00 am – 8:00 pm",
)

M["fitness"] = dict(
    label="Fitness", name="IronPulse Fitness", font="Oswald", hue=8, emoji="💪",
    p="#ff4136", a="#ff9f1c", bg="#0c0c0f", alt="#15151a", ink="#f4f4f6", card="#1a1a20", mut="#a0a0ad", line="#2a2a33",
    hero="linear-gradient(135deg,#1a1a20,#7a1410 60%,#ff4136)", dark=1,
    kind="plan", btn="Join now", cart=0, tax=18, pre="MEM", nid="plans", layout="plans",
    nav=[("Plans", "plans"), ("Programs", "about"), ("Reviews", "reviews"), ("FAQ", "faq"), ("Contact", "contact")],
    navcta=("Join now", "#plans"),
    title="Build the strongest version of you",
    sub="Certified trainers, modern equipment and classes for every level. Open from 5 am to 11 pm, all seven days.",
    c1=("See membership plans", "#plans"), c2=("Explore programs", "#about"),
    stats=[("3,000+", "active members"), ("25+", "weekly classes"), ("18", "certified trainers")],
    art=[("🏋️", "Pro equipment", "Free weights and cardio"), ("🔥", "HIIT classes", "Daily, all levels")],
    ih="Membership plans", ip="Flexible plans with a free personal training session on every sign-up.",
    cats=[],
    items=[
        I("Monthly", "Full gym access, flexible month to month", 1499, "🏃", "", 4.6, "", "/month", ["Gym floor and cardio", "Locker and shower", "2 group classes a week"]),
        I("Quarterly", "Our most popular way to build a habit", 3999, "🏋️", "", 4.8, "Most popular", "/3 months", ["Everything in Monthly", "Unlimited group classes", "1 free personal training session", "Diet consultation"]),
        I("Annual Pro", "Best value for serious training", 11999, "🏆", "", 4.9, "", "/year", ["Everything in Quarterly", "4 personal training sessions", "Body composition tracking", "Freeze up to 30 days"]),
    ],
    feat_h="Programs for every goal",
    feat=[("🏋️", "Strength training", "Progressive lifting programs for muscle and power."),
          ("🔥", "HIIT and cardio", "45-minute classes that burn fat fast."),
          ("🧘", "Yoga and mobility", "Improve flexibility and recover better."),
          ("💃", "Zumba", "High-energy dance fitness, no experience needed.")],
    cta=None,
    faq=[("Can I try before I join?", "Yes. Join the Monthly plan and get a free guided first week."),
         ("Do you offer personal training?", "Yes, with certified trainers. It is included in Quarterly and Annual plans."),
         ("What are your timings?", "Daily, 5:00 am to 11:00 pm.")],
    reviews=[R("Rahul Mehta", 5, "Lost 9 kg in four months. The trainers keep you accountable without being pushy."),
             R("Shruti Joshi", 5, "Clean gym, great equipment and the morning HIIT class is addictive."),
             R("Ganesh Naik", 4, "Great value on the annual plan. Evenings get a bit crowded.")],
    hours="Open daily · 5:00 am – 11:00 pm",
)

M["technology"] = dict(
    label="Technology", name="Nexora", font="Space Grotesk", hue=250, emoji="🤖",
    p="#7b61ff", a="#22d3ee", bg="#070a1a", alt="#0d1230", ink="#e8ecff", card="#121838", mut="#9aa4d0", line="#222b5c",
    hero="linear-gradient(135deg,#0d1230,#2d2a8f 60%,#0e7490)", dark=1,
    kind="saas", btn="Get started", cart=0, tax=18, pre="NXR", nid="pricing", layout="plans",
    nav=[("Features", "features"), ("Pricing", "pricing"), ("Reviews", "reviews"), ("FAQ", "faq"), ("Contact", "contact")],
    navcta=("Get started", "#pricing"),
    title="Work smarter with AI",
    sub="{n} automates your busywork, summarizes your documents and keeps every team on the same page. Set up in minutes.",
    c1=("Get started", "#pricing"), c2=("Explore features", "#features"),
    stats=[("48k+", "active users"), ("12 hrs", "saved per week"), ("99.9%", "uptime")],
    art=[("⚡", "Automations", "238 tasks done today"), ("📈", "+18% focus", "Compared to last week")],
    ih="Simple pricing", ip="Start free. Upgrade when your team is ready. Prices exclude GST.",
    cats=[],
    items=[
        I("Starter", "For individuals getting started", 0, "🌱", "", 0, "", "/month", ["50 AI requests a month", "Basic summaries", "2 integrations"]),
        I("Pro", "For professionals who need more", 999, "🚀", "", 0, "Most popular", "/month", ["Unlimited AI requests", "Advanced automations", "10 integrations", "Priority support"]),
        I("Business", "For growing teams", 3499, "🏢", "", 0, "", "/month", ["Everything in Pro", "Up to 25 team members", "Admin controls and audit log", "Dedicated success manager"]),
    ],
    feat_h="Everything you need to move faster",
    feat=[("🧠", "AI summaries", "Turn long documents and meetings into clear action items."),
          ("⚙️", "Workflow automation", "Connect your tools and let routine work run itself."),
          ("🔎", "Instant search", "Ask questions in plain language and get sourced answers."),
          ("🔒", "Secure by design", "Encrypted data, role-based access and full audit logs.")],
    cta=dict(h="Ready to save hours every week?", p="Create your free account in under a minute. No card needed.", b="Start free", a="book:saas:0", id="start"),
    faq=[("Is there a free plan?", "Yes. Starter is free forever with generous limits."),
         ("Can I switch plans later?", "Yes, upgrade or downgrade anytime from your dashboard."),
         ("Is my data safe?", "Your data is encrypted in transit and at rest and is never used to train public models.")],
    reviews=[R("Aditya Kulkarni", 5, "Our team saves hours every week. The automations paid for themselves in a month."),
             R("Ritika Sen", 5, "Meeting summaries are accurate and land in Slack before I am back at my desk."),
             R("Farhan Ali", 4, "Clean interface and quick setup. I would love more integrations.")],
    hours="Support: Mon–Fri · 9:00 am – 7:00 pm IST",
)

M["healthcare"] = dict(
    label="Healthcare", name="CareWell Clinic", font="Open Sans", hue=172, emoji="🩺",
    p="#0b8a7d", a="#2f80ed", bg="#f6fdfc", alt="#e3f6f3", ink="#0f3a36", card="#ffffff", mut="#557a76", line="#cdebe6",
    hero="linear-gradient(135deg,#066a62,#14a89a 60%,#2f80ed)", dark=0,
    kind="appointment", btn="Book appointment", cart=0, tax=0, pre="APT", nid="services",
    nav=[("Services", "services"), ("Why us", "about"), ("Reviews", "reviews"), ("FAQ", "faq"), ("Contact", "contact")],
    navcta=("Book appointment", "#services"),
    title="Caring for your health, close to home",
    sub="Experienced doctors, modern diagnostics and same-day appointments. Book online in a minute.",
    c1=("Book appointment", "#services"), c2=("Our services", "#about"),
    stats=[("25+", "specialist doctors"), ("20k+", "patients treated"), ("4.9★", "patient rating")],
    art=[("🕒", "Same-day slots", "No long waiting"), ("🧪", "In-house lab", "Reports in 6 hours")],
    ih="Consultations", ip="Choose a service and pick a convenient time. Pay online or at the clinic.",
    cats=[],
    items=[
        I("General Physician", "Fever, infections and routine care", 500, "🩺", "", 4.8, "", "/visit"),
        I("Dental Check-up", "Cleaning, X-ray and treatment plan", 700, "🦷", "", 4.9, "Popular", "/visit"),
        I("Pediatrics", "Child health and vaccinations", 600, "🧒", "", 4.8, "", "/visit"),
        I("Dermatology", "Skin, hair and allergy care", 800, "🧴", "", 4.7, "", "/visit"),
        I("Cardiology", "Heart check-up with ECG", 1200, "❤️", "", 4.9, "", "/visit"),
        I("Eye Examination", "Vision test and eye health", 600, "👁️", "", 4.7, "", "/visit"),
    ],
    feat_h="Care you can trust",
    feat=[("👩‍⚕️", "Experienced doctors", "Senior specialists with years of hospital experience."),
          ("🧪", "In-house diagnostics", "Blood tests, ECG and imaging under one roof."),
          ("📱", "Digital records", "Prescriptions and reports sent to your phone."),
          ("🚑", "Emergency support", "Round-the-clock ambulance coordination.")],
    cta=None,
    faq=[("Do I need to bring anything?", "Bring a photo ID and any previous reports."),
         ("Can I reschedule?", "Yes, free of charge up to 2 hours before your slot."),
         ("Do you accept insurance?", "Yes, most major insurers are accepted for consultations and tests.")],
    reviews=[R("Sunita Reddy", 5, "Very caring doctors, and no waiting. My reports reached my phone the same day."),
             R("Manoj Kumar", 5, "The dental team was gentle and explained everything clearly."),
             R("Fatima Sheikh", 4, "Easy online booking and a clean, calm clinic.")],
    hours="Open Mon–Sat · 8:00 am – 9:00 pm · Emergency 24×7",
)

M["portfolio"] = dict(
    label="Portfolio", name="Aarav Sharma", font="Poppins", hue=262, emoji="💻",
    p="#5b43e0", a="#06b6d4", bg="#f8f9ff", alt="#eceefe", ink="#1b1f3b", card="#ffffff", mut="#5d6384", line="#dfe2f6",
    hero="linear-gradient(135deg,#3a2aa8,#7b52f0 60%,#06b6d4)", dark=0,
    kind="enquiry", btn="Hire me", cart=0, tax=18, pre="ENQ", nid="work",
    nav=[("Services", "work"), ("Skills", "about"), ("Testimonials", "reviews"), ("FAQ", "faq"), ("Contact", "contact")],
    navcta=("Hire me", "#work"),
    title="I design and build products people love",
    sub="Full-stack developer and designer helping startups and small businesses ship fast, beautiful websites and apps.",
    c1=("View services", "#work"), c2=("My skills", "#about"),
    stats=[("60+", "projects delivered"), ("5 yrs", "experience"), ("4.9★", "client rating")],
    art=[("⚡", "Fast delivery", "Most sites in 2 weeks"), ("🎯", "Pixel perfect", "Designed and built by one person")],
    ih="Services", ip="Clear pricing for common projects. Custom quotes available for bigger work.",
    cats=[],
    items=[
        I("Landing Page", "Single page, responsive, SEO ready", 15000, "🚀", "", 5.0, "", "starting"),
        I("Business Website", "5–8 pages with CMS and contact forms", 35000, "🌐", "", 4.9, "Popular", "starting"),
        I("Mobile App UI/UX", "Research, wireframes and Figma prototype", 45000, "📱", "", 4.9, "", "starting"),
        I("Brand Identity", "Logo, colours, typography and guidelines", 20000, "🎨", "", 4.8, "", "starting"),
    ],
    feat_h="Skills and tools",
    feat=[("⚛️", "Frontend", "React, Next.js, TypeScript, Tailwind"),
          ("🐍", "Backend", "Python, Flask, Node.js, PostgreSQL"),
          ("🎨", "Design", "Figma, design systems, prototyping"),
          ("☁️", "Deployment", "Vercel, AWS, Docker, CI/CD")],
    cta=None,
    faq=[("How long does a project take?", "Landing pages take about a week, full websites two to four weeks."),
         ("Do you offer maintenance?", "Yes, monthly support plans are available after launch."),
         ("How do payments work?", "50% upfront and 50% on delivery.")],
    reviews=[R("Kavya Bhat, Founder", 5, "Delivered our website ahead of schedule. Clear communication throughout."),
             R("Rakesh Jain, Cafe owner", 5, "Our online orders doubled after the new site. Highly recommend."),
             R("Tanvi Shah, Product Lead", 5, "Great design sense and clean code. A pleasure to work with.")],
    hours="Replies within 24 hours · Mon–Sat",
)

M["general"] = dict(
    label="Business", name="Bluepeak Studio", font="Poppins", hue=210, emoji="✨",
    p="#2f6fed", a="#f43f8e", bg="#ffffff", alt="#eef3ff", ink="#16213d", card="#ffffff", mut="#5a6785", line="#e0e7f7",
    hero="linear-gradient(135deg,#1d4fc4,#6a4cf0 60%,#f43f8e)", dark=0,
    kind="enquiry", btn="Enquire now", cart=0, tax=18, pre="ENQ", nid="services",
    nav=[("Services", "services"), ("Why us", "about"), ("Reviews", "reviews"), ("FAQ", "faq"), ("Contact", "contact")],
    navcta=("Get in touch", "#contact"),
    title="Quality work, delivered on time",
    sub="A small team of specialists helping businesses grow with reliable service and honest pricing.",
    c1=("Our services", "#services"), c2=("Why choose us", "#about"),
    stats=[("500+", "clients served"), ("10 yrs", "in business"), ("4.8★", "client rating")],
    art=[("✅", "Reliable", "On time, every time"), ("🤝", "Trusted", "Repeat clients love us")],
    ih="What we do", ip="Tell us what you need and we will send a quote within one business day.",
    cats=[],
    items=[
        I("Consultation", "One-hour strategy session", 0, "💬", "", 4.9),
        I("Standard Package", "Complete service for small businesses", 0, "📦", "", 4.8, "Popular"),
        I("Premium Package", "End-to-end support with priority service", 0, "⭐", "", 4.9),
    ],
    feat_h="Why choose us",
    feat=[("⏱️", "On-time delivery", "We respect deadlines and communicate early."),
          ("💎", "Quality first", "Every project is reviewed before it reaches you."),
          ("💬", "Clear communication", "One point of contact from start to finish."),
          ("💰", "Honest pricing", "Fixed quotes with no surprise costs.")],
    cta=None,
    faq=[("How do I get a quote?", "Send an enquiry and we reply within one business day."),
         ("Do you work with small businesses?", "Yes, most of our clients are small and growing companies.")],
    reviews=[R("Anita Desai", 5, "Professional, prompt and easy to work with."),
             R("Sandeep Kamath", 5, "They understood exactly what we needed and delivered."),
             R("Zoya Khan", 4, "Great service and fair pricing.")],
    hours="Mon–Sat · 9:30 am – 6:30 pm",
)

CONTACT_DEFAULT_CITY = "Bengaluru"


# ============================================================
# 3. BRAND COPY (Ollama optional, fast fallback)
# ============================================================
def extract_name(prompt):
    pats = [
        r"(?:called|named|name is|branded as)\s+[\"“']?([A-Z][\w&'’.-]*(?:\s+[A-Z&][\w&'’.-]*){0,3})",
        r"(?:for|of)\s+(?:a\s+|an\s+|the\s+)?[\"“]([^\"”]{2,40})[\"”]",
    ]
    for pat in pats:
        m = re.search(pat, prompt)
        if m:
            return m.group(1).strip()
    return ""


def extract_city(prompt):
    m = re.search(r"\bin\s+([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)", prompt)
    return m.group(1) if m else ""


def sanitize_placeholder(value, fallback=""):
    text = str(value or "").strip()
    if re.fullmatch(r"\[[^\]]+\]", text):
        return fallback
    text = re.sub(r"\[(?:restaurant name|restaurant|name|city|cuisine type|cuisine|location|your [^\]]+)\]", "", text, flags=re.I)
    return re.sub(r"\s{2,}", " ", text).strip(" ,.-")


def clean_text(value, limit):
    value = re.sub(r"<[^>]*>", "", str(value or ""))
    return re.sub(r"\s+", " ", value).strip()[:limit]


def ai_copy(prompt, mode):
    if not USE_LLM:
        return {}
    ask = (
        f'Website request: "{prompt}"\nWebsite type: {mode}\n'
        'Reply with JSON only: {"name":"business name, 2-3 words, from the request if given",'
        '"tagline":"under 8 words","about":"under 30 words, no placeholders"}'
    )
    payload = {
        "model": MODEL_NAME, "stream": False, "format": "json",
        "messages": [{"role": "system", "content": "You write short website brand copy. Output JSON only."},
                     {"role": "user", "content": ask}],
        "options": {"temperature": 0.7, "num_predict": 200, "num_ctx": 2048},
    }
    try:
        r = requests.post(OLLAMA_URL, json=payload, timeout=(4, 45))
        data = json.loads(r.json()["message"]["content"])
        return {k: sanitize_placeholder(clean_text(data.get(k), 140)) for k in ("name", "tagline", "about")}
    except Exception:
        return {}


# ============================================================
# 4. SPEC BUILDER
# ============================================================
def subst(obj, name):
    if isinstance(obj, str):
        return obj.replace("{n}", name)
    if isinstance(obj, list):
        return [subst(x, name) for x in obj]
    if isinstance(obj, tuple):
        return [subst(x, name) for x in obj]
    if isinstance(obj, dict):
        return {k: subst(v, name) for k, v in obj.items()}
    return obj


def build_spec(prompt, mode):
    base = M[mode]
    ai = ai_copy(prompt, mode)
    name = sanitize_placeholder(clean_text(extract_name(prompt), 40)) or sanitize_placeholder(ai.get("name"), 40) or base["name"]
    city = sanitize_placeholder(clean_text(extract_city(prompt), 30), CONTACT_DEFAULT_CITY) or CONTACT_DEFAULT_CITY
    spec = subst(base, name)
    spec["name"] = name
    spec["mode"] = mode
    spec["city"] = city

    # Restaurant is reservation-only by default. Online ordering is enabled
    # only when the user explicitly requests it.
    if mode == "restaurant":
        ptxt = (prompt or "").lower()
        explicit_ordering = any(x in ptxt for x in ("online ordering", "order online", "food delivery", "delivery order", "add to cart", "shopping cart", "checkout", "buy now"))
        if explicit_ordering:
            spec.update(kind="order", btn="Add to cart", cart=1, tax=5, pre="ORD")
            spec["c1"] = ("Order online", "#menu")
            spec["sub"] = "Freshly prepared favourites, easy online ordering and a comfortable dining experience."
        else:
            spec.update(kind="reserve", btn="Reserve a table", cart=0, tax=0, pre="RSV")
            spec["c1"] = ("View menu", "#menu")
            spec["c2"] = ("Reserve a table", "book:reserve")
    tag = ai.get("tagline")
    spec["about"] = ai.get("about") or spec["sub"]
    if tag and len(tag) > 8:
        spec["tag"] = tag
    spec["email"] = re.sub(r"[^a-z0-9]", "", name.lower())[:18] + "@gmail.com"
    spec["phone"] = "+91 80 4120 3388"
    spec["addr"] = f"12, Main Road, {city}"
    spec.setdefault("layout", "cards")
    return spec


# ============================================================
# 5. SITE TEMPLATE (CSS + runtime JS)
# ============================================================
CSS = r"""
:root{--p:__P__;--a:__A__;--bg:__BG__;--alt:__ALT__;--ink:__INK__;--card:__CARD__;--mut:__MUT__;--line:__LINE__;--hero:__HERO__;--h:__HUE__}
*{box-sizing:border-box;margin:0}html{scroll-behavior:smooth;scroll-padding-top:76px}
body{font:16px/1.65 'Inter',system-ui,sans-serif;background:var(--bg);color:var(--ink);overflow-x:hidden}
h1,h2,h3,.brand{font-family:'__FONT__','Inter',serif;line-height:1.12}
a{color:inherit;text-decoration:none}button{font:inherit;cursor:pointer}[hidden]{display:none!important}
.w{max-width:1180px;margin:auto;padding:0 22px}.mut{color:var(--mut)}
:focus-visible{outline:3px solid var(--a);outline-offset:2px}
nav{position:sticky;top:0;z-index:60;background:color-mix(in srgb,var(--bg) 85%,transparent);backdrop-filter:blur(14px);border-bottom:1px solid var(--line)}
nav .w{display:flex;align-items:center;gap:12px;height:68px}
.brand{font-size:22px;font-weight:700;display:flex;align-items:center;gap:9px;margin-right:auto}
.lg{width:34px;height:34px;border-radius:10px;display:grid;place-items:center;background:var(--hero);font-size:18px}
.links{display:flex;gap:4px}.links a{padding:8px 13px;border-radius:99px;font-size:14px;font-weight:500;color:var(--mut)}.links a:hover{background:var(--alt);color:var(--ink)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;border:0;border-radius:99px;padding:13px 26px;font-weight:600;font-size:15px;color:#fff;background:var(--p);transition:transform .2s,box-shadow .2s}
.btn:hover{transform:translateY(-2px);box-shadow:0 12px 26px -10px var(--p)}.btn.sm{padding:9px 18px;font-size:14px}
.btn.ghost{background:transparent;color:var(--ink);border:1.5px solid var(--line)}.btn.light{background:#fff;color:#16213d}.btn.line{background:transparent;border:1.5px solid #ffffffaa}
.ic{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:12px;height:40px;min-width:40px;padding:0 10px;position:relative}
.ic b{position:absolute;top:-6px;right:-6px;background:var(--a);color:#111;font-size:11px;min-width:19px;height:19px;border-radius:99px;display:grid;place-items:center}.bg{display:none}
.hero{background:var(--hero);color:#fff;position:relative;overflow:hidden;padding:84px 0 96px}
.hero:before,.hero:after{content:"";position:absolute;border-radius:50%;filter:blur(70px);opacity:.45;animation:dr 16s ease-in-out infinite alternate}
.hero:before{width:420px;height:420px;background:var(--a);right:-100px;top:-120px}.hero:after{width:340px;height:340px;background:#fff;opacity:.15;left:-80px;bottom:-140px;animation-delay:-6s}
@keyframes dr{to{transform:translate(50px,40px) scale(1.15)}}
.hero .w{display:grid;grid-template-columns:1.1fr 1fr;gap:48px;align-items:center;position:relative;z-index:1}
.hero h1{font-size:clamp(38px,5.6vw,68px);letter-spacing:-.02em}.hero p{font-size:18px;margin:18px 0 28px;opacity:.92;max-width:520px}
.hero .cta{display:flex;gap:12px;flex-wrap:wrap}
.stats{display:flex;gap:34px;margin-top:38px;flex-wrap:wrap}.stats b{display:block;font:700 26px 'Inter'}.stats span{font-size:13px;opacity:.85}
.art{position:relative;height:400px}
.art .big{position:absolute;inset:20px 30px 20px 10px;border-radius:32px;background:linear-gradient(145deg,#ffffff40,#ffffff12);border:1px solid #ffffff55;backdrop-filter:blur(10px);display:grid;place-items:center;font-size:150px;box-shadow:0 40px 80px -30px #0007}
.fc{position:absolute;background:var(--card);color:var(--ink);border-radius:16px;padding:12px 16px;display:flex;gap:12px;align-items:center;box-shadow:0 20px 40px -14px #0006;animation:fl 6s ease-in-out infinite}
.fc span{font-size:26px}.fc b{display:block;font-size:14px;line-height:1.2}.fc small{color:var(--mut);font-size:12px}
.fc.a{left:-10px;top:40px}.fc.b{right:-6px;bottom:30px;animation-delay:-3s}@keyframes fl{50%{transform:translateY(-10px)}}
.sec{padding:84px 0}.sec.alt{background:var(--alt)}.hd{max-width:640px;margin-bottom:36px}.hd h2{font-size:clamp(28px,3.8vw,44px);margin-bottom:10px}.hd p{color:var(--mut)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:22px}
.card{background:var(--card);border:1px solid var(--line);border-radius:22px;overflow:hidden;transition:transform .25s,box-shadow .25s}
.card:hover{transform:translateY(-5px);box-shadow:0 24px 44px -24px #0005}
.vis{height:170px;display:grid;place-items:center;font-size:72px;background:radial-gradient(circle at 25% 20%,hsl(var(--v) 90% 78%),transparent 55%),linear-gradient(135deg,hsl(var(--v) 70% 52%),hsl(calc(var(--v) + 22) 62% 34%))}
.vis span{filter:drop-shadow(0 10px 14px #0005)}.bd{padding:18px 20px 20px}.bd h3{font-size:20px;margin:6px 0 4px}.bd p{font-size:14px}
.tag{display:inline-block;background:color-mix(in srgb,var(--a) 22%,transparent);color:var(--ink);font-size:12px;font-weight:600;padding:3px 11px;border-radius:99px}
.rt{color:#f5a623;font-size:13px;font-weight:600;margin-top:6px}.row{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:14px}
.pr{font:700 22px 'Inter'}.pr small{font-size:13px;font-weight:500;color:var(--mut);margin-left:3px}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:26px}
.chip{border:1.5px solid var(--line);background:var(--card);color:var(--ink);border-radius:99px;padding:8px 18px;font-size:14px;font-weight:500}.chip.on{background:var(--p);color:#fff;border-color:var(--p)}
.plan{padding:28px;display:flex;flex-direction:column}.plan.pop{border:2px solid var(--p);box-shadow:0 30px 60px -30px var(--p)}.plan h3{font-size:24px;margin-top:8px}
.plan .pr{font-size:38px;margin:14px 0}.plan ul{list-style:none;padding:0;margin:0 0 24px;display:grid;gap:10px;flex:1;font-size:15px}.plan li:before{content:"✓";color:var(--p);font-weight:700;margin-right:10px}
.feat{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:22px}.feat .card{padding:26px}.feat .e{font-size:34px}.feat h3{font-size:19px;margin:10px 0 6px}.feat p{font-size:14px;color:var(--mut)}
.band{background:var(--hero);color:#fff;border-radius:30px;padding:54px 36px;text-align:center}.band h2{font-size:clamp(26px,3.6vw,40px)}.band p{margin:10px auto 24px;max-width:520px;opacity:.9}
.sum2{display:flex;align-items:center;gap:22px;flex-wrap:wrap;margin-bottom:30px}.sum2 .n{font:700 54px 'Inter'}.rev{padding:22px}.rev p{margin:10px 0 14px;font-size:15px}
.av{width:38px;height:38px;border-radius:50%;background:var(--hero);color:#fff;display:inline-grid;place-items:center;font-weight:700;margin-right:10px;vertical-align:middle}
.rf{margin-top:30px;padding:26px;max-width:640px}.rf h3{margin-bottom:12px}
details{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px 20px;margin-bottom:12px}summary{font-weight:600;cursor:pointer}details p{margin-top:8px;color:var(--mut)}
label{display:block;font-size:13px;font-weight:600;margin-bottom:12px}
input,select,textarea{width:100%;font:15px 'Inter';margin-top:5px;padding:12px 14px;border-radius:12px;border:1.5px solid var(--line);background:var(--bg);color:var(--ink)}
input:focus,select:focus,textarea:focus{border-color:var(--p);outline:none}.err{color:#ef4444;font-weight:500;display:block;min-height:0}
.two{display:grid;grid-template-columns:1fr 1fr;gap:0 14px}.cgrid{display:grid;grid-template-columns:1fr 1.2fr;gap:36px}.cg2{padding:26px}
.ci{display:grid;gap:14px;margin-top:18px}.ci div{display:flex;gap:12px}.ci span{font-size:20px}
footer{background:var(--alt);border-top:1px solid var(--line);padding:40px 0 30px;font-size:14px}
footer .w{display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap}footer a{color:var(--mut);margin-right:16px}
.stars button{background:none;border:0;font-size:28px;color:#c4c4cc;padding:0 2px}.stars button.on{color:#f5a623}
.modal{position:fixed;inset:0;z-index:100;background:#0009;backdrop-filter:blur(6px);display:grid;place-items:center;padding:14px}
.sheet{background:var(--card);color:var(--ink);border-radius:26px;width:100%;max-width:560px;max-height:94vh;overflow:auto;padding:26px;position:relative;animation:up .3s}
@keyframes up{from{opacity:0;transform:translateY(18px)}}
.x{position:absolute;right:16px;top:16px;border:0;background:var(--alt);color:var(--ink);width:34px;height:34px;border-radius:50%;font-size:18px}
.sheet h3{font-size:24px;margin-bottom:4px}.sum{background:var(--alt);border-radius:16px;padding:14px 16px;margin:6px 0 16px;font-size:14px}.sum div{display:flex;justify-content:space-between;padding:3px 0}.sum .t{font-weight:700;font-size:17px;border-top:1px dashed var(--line);margin-top:6px;padding-top:8px}
.tabs{display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap}.tabs button{flex:1;border:1.5px solid var(--line);background:var(--card);color:var(--ink);border-radius:12px;padding:10px;font-size:14px;font-weight:600}.tabs button.on{border-color:var(--p);background:color-mix(in srgb,var(--p) 14%,transparent)}
.ok{text-align:center;padding:10px 0}.tick{width:72px;height:72px;border-radius:50%;margin:0 auto 14px;display:grid;place-items:center;color:#fff;font-size:34px;background:linear-gradient(135deg,#22c55e,#14b8a6);animation:pop .5s cubic-bezier(.2,1.6,.4,1)}@keyframes pop{from{transform:scale(0)}}
.ref{display:inline-block;background:var(--alt);padding:6px 14px;border-radius:99px;font:600 14px monospace;margin:10px 0}.det{text-align:left;margin-top:12px}
.dr{position:fixed;top:0;right:0;bottom:0;width:min(430px,100%);z-index:90;background:var(--card);color:var(--ink);transform:translateX(105%);transition:transform .3s;display:flex;flex-direction:column}.dr.open{transform:none;box-shadow:-20px 0 60px #0005}
.dh{padding:20px;display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid var(--line)}.dh h3{font-size:22px}.db{flex:1;overflow:auto;padding:16px 20px}.df{padding:18px 20px;border-top:1px solid var(--line)}
.ci2{display:flex;gap:12px;align-items:center;padding:12px 0;border-bottom:1px solid var(--line)}.ci2 .e{font-size:30px}.ci2 .i{flex:1;font-size:14px}.ci2 b{display:block}
.q{display:flex;align-items:center;gap:8px}.q button{width:28px;height:28px;border-radius:8px;border:1px solid var(--line);background:var(--alt);color:var(--ink)}
.bk{position:fixed;inset:0;z-index:80;background:#0007}.toast{position:fixed;left:50%;bottom:26px;transform:translateX(-50%);z-index:200;background:#111827;color:#fff;padding:12px 22px;border-radius:14px;box-shadow:0 14px 40px #0006;font-size:14px;animation:up .3s}
@media(max-width:860px){nav .btn.sm{display:none}.brand{white-space:nowrap}.hero .w,.cgrid{grid-template-columns:1fr}.art{height:300px}.art .big{font-size:100px}.hero{padding:56px 0 64px}.sec{padding:60px 0}.bg{display:inline-block}
.links{display:none;position:absolute;left:0;right:0;top:68px;background:var(--bg);flex-direction:column;padding:12px 22px;border-bottom:1px solid var(--line)}.links.open{display:flex}}
@media(max-width:520px){.two{grid-template-columns:1fr}.stats{gap:22px}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
"""

JS = r"""
(function(){
const D=window.P2W,$=(s,e=document)=>e.querySelector(s),$$=(s,e=document)=>[...e.querySelectorAll(s)];
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=n=>'₹'+Math.round(n).toLocaleString('en-IN'),today=new Date().toISOString().slice(0,10);
let cart=[],filter='All',reviews=D.reviews.slice(),B=null,pm='upi',rate=5;
const K={order:['Complete your order','Order placed',1,D.mode==='restaurant'?'Pay on delivery':'Cash on delivery'],reserve:['Reserve a table','Table reserved',0],room:['Book your stay','Room booked',1,'Pay at hotel'],
package:['Book this package','Package booked',1],course:['Enroll in this course','Enrollment confirmed',1],plan:['Join the gym','Membership active',1],saas:['Create your account','Account created',1],
appointment:['Book your appointment','Appointment confirmed',1,'Pay at clinic'],enquiry:['Send your enquiry','Enquiry sent',0]};
const sel=a=>a.map(x=>x);
const F={order:[['addr','Delivery address','textarea']],reserve:[['date','Date','date'],['time','Time','select',['12:30 pm','1:30 pm','7:00 pm','8:00 pm','9:00 pm']],['guests','Guests','select',['2 guests','3 guests','4 guests','5–6 guests','7–8 guests']]],
room:[['cin','Check-in','date'],['cout','Check-out','date'],['guests','Guests','select',['1 guest','2 guests','3 guests','4 guests']],['note','Special requests','textarea',0,0]],
package:[['date','Travel date','date'],['trav','Travellers','number'],['from','Departure city','text']],
course:[['qual','Qualification','select',['Class 12','Diploma','Bachelor\'s degree','Master\'s degree','Working professional']],['batch','Preferred batch','select',['Weekday morning','Weekday evening','Weekend']]],
plan:[['start','Start date','date'],['goal','Your goal','select',['Lose weight','Build muscle','Stay fit','Improve stamina']]],
saas:[['org','Organization','text'],['team','Team size','select',['Just me','2–10','11–50','51–200','200+']]],
appointment:[['date','Preferred date','date'],['slot','Time slot','select',['9:00 am','11:00 am','2:00 pm','4:30 pm','6:30 pm']],['reason','Reason for visit','textarea',0,0]],
enquiry:[['org','Organization','text',0,0],['budget','Budget','select',['Under ₹25,000','₹25,000 – ₹75,000','₹75,000 – ₹2,00,000','Above ₹2,00,000']],['brief','Tell us what you need','textarea']]};
const common=[['name','Full name','text'],['email','Email','email'],['phone','Phone number','tel']];
if(D.mode==='education'||D.mode==='fitness'||D.mode==='healthcare')common.splice(1,0,['age','Age','number']);
const vis=(e,i)=>`<div class="vis" style="--v:${(D.hue+(i%5)*14-28+360)%360}"><span>${e}</span></div>`;
const stars=r=>'★'.repeat(Math.round(r))+'☆'.repeat(5-Math.round(r));
const act=a=>`data-a="${a}"`;
const cta=([l,a],c='')=>a[0]==='#'?`<a class="btn ${c}" href="${a}">${l}</a>`:`<button class="btn ${c}" ${act(a)}>${l}</button>`;
function card(it,i){
 if(D.layout==='plans')return `<article class="card plan${it.t?' pop':''}">${it.t?`<span class="tag">${it.t}</span>`:''}<h3>${it.n}</h3><p class="mut">${it.d}</p><div class="pr">${it.p?money(it.p):'Free'}<small>${it.u}</small></div><ul>${it.f.map(x=>`<li>${x}</li>`).join('')}</ul><button class="btn ${it.t?'':'ghost'}" ${act('book:'+D.kind+':'+i)}>${D.btn}</button></article>`;
 return `<article class="card">${vis(it.e,i)}<div class="bd">${it.t?`<span class="tag">${it.t}</span>`:''}<h3>${it.n}</h3><p class="mut">${it.d}</p>${it.r?`<div class="rt">★ ${it.r.toFixed(1)}</div>`:''}<div class="row"><div class="pr">${it.p?money(it.p):'Get a quote'}<small>${it.p?it.u:''}</small></div><button class="btn sm" ${act((D.cart?'add:':'book:'+D.kind+':')+i)}>${D.btn}</button></div></div></article>`}
const grid=()=>D.items.map((it,i)=>[it,i]).filter(([it])=>filter==='All'||it.c===filter).map(([it,i])=>card(it,i)).join('');
function revHTML(){const n=reviews.length,avg=reviews.reduce((s,r)=>s+r.r,0)/n;
 return `<div class="sum2"><div class="n">${avg.toFixed(1)}</div><div><div class="rt" style="font-size:22px">${stars(avg)}</div><div class="mut">Based on ${n} review${n>1?'s':''}</div></div></div>
 <div class="grid">${reviews.map(r=>`<div class="card rev"><div class="rt">${stars(r.r)}</div><p>“${esc(r.t)}”</p><span class="av">${esc(r.n[0])}</span><b>${esc(r.n)}</b></div>`).join('')}</div>
 <form class="card rf" id="rf" novalidate><h3>Share your experience</h3><div class="stars" id="stars">${[1,2,3,4,5].map(i=>`<button type="button" data-star="${i}" aria-label="${i} stars" class="${i<=rate?'on':''}">★</button>`).join('')}</div>
 <label>Your name<input id="rn" autocomplete="name"></label><label>Your review<textarea id="rt" rows="3"></textarea></label><button class="btn">Submit review</button></form>`}
function render(){
 const fixed=D.sections;
 $('#app').innerHTML=`<nav><div class="w"><a class="brand" href="#top"><span class="lg">${D.emoji}</span>${esc(D.name)}</a>
 <div class="links" id="links">${D.nav.map(([l,i])=>`<a href="#${i}">${l}</a>`).join('')}</div>
 ${D.cart?`<button class="ic" id="cartBtn" aria-label="Open cart">🛒<b id="cc">0</b></button>`:''}${cta(D.navcta,'sm')}<button class="ic bg" id="burger" aria-label="Menu">☰</button></div></nav>
 <header class="hero" id="top"><div class="w"><div><h1>${D.title}</h1><p>${esc(D.tag?D.tag+'. ':'')}${D.sub}</p><div class="cta">${cta(D.c1,'light')}${cta(D.c2,'line')}</div>
 <div class="stats">${D.stats.map(s=>`<div><b>${s[0]}</b><span>${s[1]}</span></div>`).join('')}</div></div>
 <div class="art"><div class="big">${D.emoji}</div><div class="fc a"><span>${D.art[0][0]}</span><div><b>${D.art[0][1]}</b><small>${D.art[0][2]}</small></div></div><div class="fc b"><span>${D.art[1][0]}</span><div><b>${D.art[1][1]}</b><small>${D.art[1][2]}</small></div></div></div></div></header>
 <section class="sec" id="${D.nid}"><div class="w"><div class="hd"><h2>${D.ih}</h2><p>${D.ip}</p></div>
 ${D.cats.length?`<div class="chips">${['All',...D.cats].map(c=>`<button class="chip${c===filter?' on':''}" data-cat="${c}">${c}</button>`).join('')}</div>`:''}<div class="grid" id="grid">${grid()}</div></div></section>
 <section class="sec alt" id="about"><div class="w"><div class="hd"><h2>${D.feat_h}</h2><p>${esc(D.about)}</p></div><div class="feat">${D.feat.map(f=>`<div class="card"><div class="e">${f[0]}</div><h3>${f[1]}</h3><p>${f[2]}</p></div>`).join('')}</div></div></section>
 ${D.cta?`<section class="sec" id="${D.cta.id}"><div class="w"><div class="band"><h2>${D.cta.h}</h2><p>${D.cta.p}</p>${cta([D.cta.b,D.cta.a],'light')}</div></div></section>`:''}
 <section class="sec${D.cta?' alt':''}" id="reviews"><div class="w"><div class="hd"><h2>What our customers say</h2></div><div id="revbox">${revHTML()}</div></div></section>
 <section class="sec${D.cta?'':' alt'}" id="faq"><div class="w" style="max-width:800px"><div class="hd"><h2>Frequently asked questions</h2></div>${D.faq.map(f=>`<details><summary>${f[0]}</summary><p>${f[1]}</p></details>`).join('')}</div></section>
 <section class="sec" id="contact"><div class="w cgrid"><div><h2 style="font-size:36px">Get in touch</h2><p class="mut" style="margin-top:8px">We usually reply within a few hours.</p>
 <div class="ci"><div><span>📍</span>${esc(D.addr)}</div><div><span>📞</span>${D.phone}</div><div><span>✉️</span>${esc(D.email)}</div><div><span>🕒</span>${D.hours}</div></div></div>
 <form class="card cg2" id="cf" novalidate><div class="two"><label>Name<input id="cn"><small class="err"></small></label><label>Email<input id="ce" type="email"><small class="err"></small></label></div>
 <label>Message<textarea id="cm" rows="4"></textarea><small class="err"></small></label><button class="btn">Send message</button></form></div></section>
 <footer><div class="w"><div><b class="brand">${esc(D.name)}</b><div class="mut">© ${new Date().getFullYear()} ${esc(D.name)}. All rights reserved.</div></div><div>${D.nav.map(([l,i])=>`<a href="#${i}">${l}</a>`).join('')}</div></div></footer>
 <div class="bk" id="bk" hidden></div><aside class="dr" id="dr" aria-label="Cart"></aside><div class="modal" id="md" hidden><div class="sheet" id="sh" role="dialog" aria-modal="true"></div></div>`}
function toast(m){$('.toast')&&$('.toast').remove();const t=document.createElement('div');t.className='toast';t.textContent=m;document.body.appendChild(t);setTimeout(()=>t.remove(),2600)}
/* ---------- cart ---------- */
function addCart(i){const it=D.items[i],c=cart.find(x=>x.i===i);c?c.q++:cart.push({i,n:it.n,p:it.p,e:it.e,q:1});cartUI();toast('🛒 '+it.n+' added to cart')}
function cartUI(){const n=cart.reduce((s,c)=>s+c.q,0);$('#cc')&&($('#cc').textContent=n);
 const sub=cart.reduce((s,c)=>s+c.p*c.q,0),dr=$('#dr');if(!dr)return;
 dr.innerHTML=`<div class="dh"><h3>Your cart</h3><button class="x" style="position:static" data-a="closecart" aria-label="Close cart">✕</button></div>
 <div class="db">${cart.length?cart.map((c,k)=>`<div class="ci2"><span class="e">${c.e}</span><div class="i"><b>${c.n}</b>${money(c.p)} each</div><div class="q"><button data-a="q:${k}:-1" aria-label="Less">−</button>${c.q}<button data-a="q:${k}:1" aria-label="More">+</button></div></div>`).join(''):'<div class="ok" style="padding:60px 0"><div style="font-size:54px">🛒</div><h3>Your cart is empty</h3><p class="mut">Add something from the menu to get started.</p></div>'}</div>
 <div class="df"><div class="sum"><div><span>Subtotal</span><span>${money(sub)}</span></div><div><span>GST (${D.tax}%)</span><span>${money(sub*D.tax/100)}</span></div><div class="t"><span>Total</span><span>${money(sub*(1+D.tax/100))}</span></div></div>
 <button class="btn" style="width:100%" data-a="checkout" ${cart.length?'':'disabled'}>Checkout</button></div>`}
const openCart=()=>{cartUI();$('#dr').classList.add('open');$('#bk').hidden=false};
const closeCart=()=>{$('#dr').classList.remove('open');$('#bk').hidden=true};
/* ---------- booking / payment ---------- */
const val=id=>($('#f_'+id)||{}).value||'';
function nights(){const a=val('cin'),b=val('cout');if(!a||!b)return 1;return Math.max(1,Math.round((new Date(b)-new Date(a))/864e5))}
function calc(){let sub,label;
 if(B.kind==='order'){sub=cart.reduce((s,c)=>s+c.p*c.q,0);label=cart.reduce((s,c)=>s+c.q,0)+' items'}
 else{const p=B.item?B.item.p:0;let q=1;if(B.kind==='room'){q=nights();label=q+' night'+(q>1?'s':'')}else if(B.kind==='package'){q=Math.max(1,+val('trav')||1);label=q+' traveller'+(q>1?'s':'')}else label=B.item?B.item.n:'';sub=p*q}
 const tax=sub*D.tax/100;return {sub,tax,total:sub+tax,label}}
const sumHTML=()=>{const c=calc();return `<div class="sum"><div><span>${B.item?B.item.n:'Your order'}</span><span>${c.label}</span></div>${c.sub?`<div><span>Subtotal</span><span>${money(c.sub)}</span></div>${D.tax?`<div><span>GST (${D.tax}%)</span><span>${money(c.tax)}</span></div>`:''}<div class="t"><span>Total</span><span>${money(c.total)}</span></div>`:''}</div>`};
function fld([id,l,t,o,r]){let h;if(t==='select')h=`<select id="f_${id}">${o.map(x=>`<option>${esc(x)}</option>`).join('')}</select>`;else if(t==='textarea')h=`<textarea id="f_${id}" rows="3"></textarea>`;
 else h=`<input id="f_${id}" type="${t}"${t==='date'?` min="${today}"`:''}${t==='number'?(id==='age'?' min="3" max="100"':' min="1" max="20" value="2"'):''}>`;
 return `<label>${l}${r===0?'':' *'}${h}<small class="err" id="e_${id}"></small></label>`}
const fields=()=>common.concat(F[B.kind]||[]);
function openModal(h){$('#sh').innerHTML=`<button class="x" data-a="close" aria-label="Close">✕</button>`+h;$('#md').hidden=false;document.body.style.overflow='hidden'}
function closeModal(){$('#md').hidden=true;document.body.style.overflow=''}
function openBook(kind,item){closeCart();B={kind,item,data:{}};
 if(kind==='order'&&!cart.length){toast('Your cart is empty');return}
 const f=fields(),pairs=[];for(let i=0;i<f.length;i+=1)pairs.push(fld(f[i]));
 openModal(`<h3>${K[kind][0]}</h3><p class="mut" style="margin-bottom:14px">${B.item?B.item.n:D.name}</p><form id="bf" novalidate>${pairs.slice(0,2).join('')?`<div class="two">${pairs.slice(0,2).join('')}</div>`:''}${pairs.slice(2).join('')}<div id="sm">${sumHTML()}</div><button class="btn" style="width:100%">${needPay()?'Continue to payment':K[kind][1]==='Enquiry sent'?'Send enquiry':'Confirm'}</button></form>`);
 if(kind==='room'){const ci=$('#f_cin'),co=$('#f_cout');ci.addEventListener('change',()=>{const d=new Date(ci.value);d.setDate(d.getDate()+1);co.min=d.toISOString().slice(0,10)})}}
const needPay=()=>K[B.kind][2]&&calc().total>0;
function check(list){let ok=true;list.forEach(([id,l,t,o,r])=>{const v=val(id).trim();let m='';
 if(r!==0&&!v)m='This field is required';
 else if(id==='email'&&!/^\S+@\S+\.\S+$/.test(v))m='Enter a valid email address';
 else if(id==='phone'&&!/^[6-9]\d{9}$/.test(v.replace(/\D/g,'').slice(-10)))m='Enter a 10-digit mobile number';
 else if(t==='date'&&v&&v<today)m='Choose today or a later date';
 else if(id==='cout'&&v&&v<=val('cin'))m='Must be after check-in';
 else if(id==='trav'&&(+v<1||+v>20))m='Enter 1 to 20 travellers';
 const e=$('#e_'+id);e&&(e.textContent=m);if(m)ok=false});return ok}
function payStep(){const c=calc(),x=K[B.kind][3];
 openModal(`<h3>Payment</h3><p class="mut" style="margin-bottom:12px">Secure checkout · Demo mode, no real money is charged</p>${sumHTML()}
 <div class="tabs" id="tabs"><button data-pm="upi" class="${pm==='upi'?'on':''}">UPI</button><button data-pm="card" class="${pm==='card'?'on':''}">Card</button>${x?`<button data-pm="cod" class="${pm==='cod'?'on':''}">${x}</button>`:''}</div>
 <form id="pf" novalidate>${pm==='upi'?`<label>UPI ID<input id="p_upi" placeholder="yourname@bank"><small class="err" id="e_pay"></small></label>`:pm==='card'?`<label>Card number<input id="p_cn" inputmode="numeric" maxlength="19" placeholder="0000 0000 0000 0000"></label><div class="two"><label>Expiry<input id="p_ex" maxlength="5" placeholder="MM/YY"></label><label>CVV<input id="p_cv" type="password" maxlength="3" inputmode="numeric"></label></div><small class="err" id="e_pay"></small>`:`<p class="mut" style="margin-bottom:14px">You can pay when you ${B.kind==='room'?'arrive at the hotel':B.kind==='appointment'?'visit the clinic':'receive your order'}.</p>`}
 <button class="btn" style="width:100%" id="pay">${pm==='cod'?'Confirm booking':'Pay '+money(c.total)}</button></form>
 <button class="btn ghost sm" style="margin-top:10px" data-a="back">← Back</button>`)}
function payOK(){const e=$('#e_pay');let m='';
 if(pm==='upi'&&!/^[\w.\-]{2,}@[a-z]{2,}$/i.test($('#p_upi').value.trim()))m='Enter a valid UPI ID like name@bank';
 if(pm==='card'){const n=$('#p_cn').value.replace(/\s/g,'');if(!/^\d{16}$/.test(n)||!/^(0[1-9]|1[0-2])\/\d{2}$/.test($('#p_ex').value)||!/^\d{3}$/.test($('#p_cv').value))m='Check card number, expiry (MM/YY) and CVV'}
 e&&(e.textContent=m);return !m}
function done(paid){const c=calc(),ref=D.pre+'-'+Math.floor(100000+Math.random()*900000),k=K[B.kind];
 const rows=[];if(B.item)rows.push(['Item',B.item.n]);fields().forEach(([id,l])=>{const v=B.data[id];if(v&&!['name','email','phone','note','brief','reason','addr'].includes(id))rows.push([l,v])});
 if(B.kind==='room')rows.push(['Duration',c.label]);if(B.kind==='order')rows.push(['Items',c.label]);if(B.kind==='package')rows.push(['Travellers',c.label]);
 if(c.total)rows.push([paid?'Amount paid':'Amount payable',money(c.total)]);
 openModal(`<div class="ok"><div class="tick">✓</div><h3>${k[1]}!</h3><p class="mut">Thank you, ${esc(B.data.name.split(' ')[0])}. A confirmation has been sent to ${esc(B.data.email)}.</p><div class="ref">${ref}</div>
 <div class="sum det">${rows.map(r=>`<div><span>${r[0]}</span><span>${esc(r[1])}</span></div>`).join('')}</div><button class="btn" data-a="close">Done</button></div>`);
 if(B.kind==='order'){cart=[];cartUI()}}
/* ---------- events ---------- */
function go(id){const t=document.getElementById(id);t&&t.scrollIntoView({behavior:'smooth'})}
function doAct(a){const [k,x,y]=a.split(':');
 if(a[0]==='#')return go(a.slice(1));
 if(k==='add')return addCart(+x);
 if(k==='book')return openBook(x,y!==undefined?D.items[+y]:null);
 if(k==='close')return closeModal();
 if(k==='closecart')return closeCart();
 if(k==='q'){const c=cart[+x];c.q+=+y;if(c.q<1)cart.splice(+x,1);return cartUI()}
 if(k==='checkout')return openBook('order',null);
 if(k==='back')return openBook(B.kind,B.item)}
document.addEventListener('click',e=>{
 const a=e.target.closest('[data-a]');if(a){e.preventDefault();return doAct(a.dataset.a)}
 const l=e.target.closest('a[href^="#"]');if(l&&l.getAttribute('href').length>1){e.preventDefault();go(l.getAttribute('href').slice(1));$('#links').classList.remove('open');return}
 if(e.target.closest('#cartBtn'))return openCart();
 if(e.target.id==='bk')return closeCart();
 if(e.target.id==='md')return closeModal();
 if(e.target.closest('#burger'))return $('#links').classList.toggle('open');
 const c=e.target.closest('[data-cat]');if(c){filter=c.dataset.cat;$$('.chip').forEach(x=>x.classList.toggle('on',x===c));$('#grid').innerHTML=grid();return}
 const s=e.target.closest('[data-star]');if(s){rate=+s.dataset.star;$$('#stars button').forEach((b,i)=>b.classList.toggle('on',i<rate));return}
 const p=e.target.closest('[data-pm]');if(p){pm=p.dataset.pm;payStep()}});
document.addEventListener('keydown',e=>{if(e.key==='Escape'){closeModal();closeCart()}});
document.addEventListener('input',e=>{if(e.target.closest('#bf')){$('#sm').innerHTML=sumHTML()}
 if(e.target.id==='p_cn')e.target.value=e.target.value.replace(/\D/g,'').replace(/(.{4})/g,'$1 ').trim();
 if(e.target.id==='p_ex'){let v=e.target.value.replace(/\D/g,'');e.target.value=v.length>2?v.slice(0,2)+'/'+v.slice(2,4):v}});
document.addEventListener('submit',e=>{e.preventDefault();const f=e.target.id;
 if(f==='bf'){const list=fields();if(!check(list))return;B.data=Object.fromEntries(list.map(x=>[x[0],val(x[0]).trim()]));needPay()?(pm='upi',payStep()):done(false)}
 else if(f==='pf'){if(!payOK())return;const b=$('#pay');b.disabled=true;b.textContent='Processing…';setTimeout(()=>done(pm!=='cod'),1300)}
 else if(f==='cf'){let ok=true;[['cn','Enter your name'],['ce','Enter a valid email'],['cm','Write a short message']].forEach(([id,m])=>{const el=$('#'+id),bad=!el.value.trim()||(id==='ce'&&!/^\S+@\S+\.\S+$/.test(el.value));el.parentElement.querySelector('.err').textContent=bad?m:'';if(bad)ok=false});
  if(ok){toast('✅ Message sent. We will reply soon.');e.target.reset()}}
 else if(f==='rf'){const n=$('#rn').value.trim(),t=$('#rt').value.trim();if(!n||t.length<5){toast('Add your name and a short review');return}
  reviews.unshift({n,r:rate,t});$('#revbox').innerHTML=revHTML();toast('⭐ Thank you for your review!')}});
render();cartUI();
})();
"""


def build_site(prompt, mode):
    spec = build_spec(prompt, mode)
    css = CSS
    for key, token in [("p", "__P__"), ("a", "__A__"), ("bg", "__BG__"), ("alt", "__ALT__"), ("ink", "__INK__"),
                       ("card", "__CARD__"), ("mut", "__MUT__"), ("line", "__LINE__"), ("hero", "__HERO__"), ("hue", "__HUE__")]:
        css = css.replace(token, str(spec[key]))
    css = css.replace("__FONT__", spec["font"])
    spec["sections"] = True
    data = json.dumps(spec, ensure_ascii=False).replace("</", "<\\/")
    font = spec["font"].replace(" ", "+")
    title = htmllib.escape(spec["name"])
    scheme = "dark" if spec["dark"] else "light"
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        f'<meta name="color-scheme" content="{scheme}">\n'
        f"<title>{title} — {htmllib.escape(spec['title'])}</title>\n"
        '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
        f'<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family={font}:wght@500;700&display=swap">\n'
        f"<style>{css}</style>\n</head>\n<body>\n<div id=\"app\"></div>\n"
        f"<script>window.P2W={data};</script>\n<script>{JS}</script>\n</body>\n</html>"
    ), spec


# ============================================================
# 6. VALIDATION
# ============================================================
def validate_website(html, mode):
    errors = []
    low = html.lower()
    for token, msg in [("<!doctype html", "Missing DOCTYPE"), ("viewport", "Missing viewport"), ("<style", "Missing CSS"),
                       ("<script", "Missing JavaScript"), ('id="app"', "Missing app root")]:
        if token not in low:
            errors.append(msg)
    for bad in ("lorem ipsum", "placeholder.com", "placehold.co", "your text here", "[restaurant name]", "[city]", "[cuisine type]", "[name]", "[location]"):
        if bad in low:
            errors.append("Placeholder content found: " + bad)
    has_cart = '"cart": 1' in html
    if has_cart and mode not in ("restaurant", "ecommerce"):
        errors.append("Cart enabled on a non-shopping site")
    if mode == "restaurant":
        # Default restaurant requirement: reservation flow, not shopping flow.
        # Explicit online-ordering prompts are allowed to enable the cart.
        if not has_cart:
            for bad in ("add to cart", "shopping cart", "checkout", "buy now"):
                if bad in low:
                    errors.append("Restaurant reservation site contains shopping action: " + bad)
                    break
    return errors


# ============================================================
# 7. ROUTES (same contract your dashboard already uses)
# ============================================================
@app.route("/")
def home():
    return render_template("index.html")


@app.route("/generate", methods=["POST"])
def generate_website():
    try:
        data = request.get_json(silent=True)
        if not data:
            return jsonify({"error": "No data received."}), 400
        prompt = (data.get("prompt") or "").strip()
        if not prompt:
            return jsonify({"error": "Please describe the website you want."}), 400

        mode = detect_site_mode(prompt)
        html, spec = build_site(prompt, mode)
        errors = validate_website(html, mode)

        return jsonify({
            "success": True,
            "html": html,
            "theme": M[mode]["label"],
            "site_mode": mode,
            "name": spec["name"],
            "valid": len(errors) == 0,
            "errors": errors,
        })
    except Exception as error:
        return jsonify({"error": str(error)}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)