export const CLUB = {
  name: process.env.NEXT_PUBLIC_GYM_NAME || "TEAM MUSCLE FITNESS",
  portalTitle: "TEAM MUSCLE FITNESS — Member & Club Portal",
  portalSubdomain: "portal.teammusclefitness.com",
  portalUrl: process.env.NEXT_PUBLIC_PORTAL_URL || "https://portal.teammusclefitness.com",
  shortMark: "TMF",
  tagline: "Transform Your Body, Transform Your Life",
  subtitle:
    "Official interactive member hub for TEAM MUSCLE FITNESS, Bowenpally. Book classes, carry your digital pass, log lifts, and train with Hyderabad's top coaches.",
  address:
    "Vegetable Market, Opposite Al Ridaan Hotel, Anjaiah Nagar, Bowenpally, Hyderabad, Secunderabad, Telangana 500009",
  phoneDisplay: "077025 53859",
  phoneHref: "tel:07702553859",
  whatsappDigits: process.env.NEXT_PUBLIC_GYM_WHATSAPP || "917702553859",
  email: "Tmfitness71@gmail.com",
  mainSiteUrl: process.env.NEXT_PUBLIC_MAIN_SITE_URL || "https://www.teammusclefitness.com",
  mapsUrl: "https://maps.app.goo.gl/7U11gSJCbmX8zScS9",
  instagramUrl: "https://www.instagram.com/team_muscle_fitness_gym/",
  facebookUrl: "https://www.facebook.com/108621378746408",
  hours: {
    weekdays: "Mon – Sat: 6:00 AM – 11:00 AM & 5:00 PM – 10:00 PM",
    sunday: "Sunday: 6:00 AM – 10:00 AM",
  },
};

export const DEVELOPER = {
  name: "Hemant Kumar",
  role: "AI Engineer & Full-Stack Developer",
  location: "Tirumalagiri, Secunderabad, Telangana – 500015",
  email: "hkoffice2402@gmail.com",
  phoneDisplay: "+91 8686545253",
  phoneHref: "tel:+918686545253",
};

export const TMF_PLANS = [
  {
    name: "Basic",
    monthly: 1999,
    popular: false,
    description: "Perfect for beginners starting their fitness journey.",
    perks: [
      "Access to gym facilities",
      "Basic equipment usage",
      "Locker facility",
      "Monthly fitness assessment",
      "Group workout sessions",
      "Gym access during working hours",
    ],
  },
  {
    name: "Silver",
    monthly: 2999,
    popular: true,
    description: "Great value with personal training sessions.",
    perks: [
      "Everything in Basic",
      "2 Personal trainer sessions / month",
      "Nutrition guidance",
      "Progress tracking & reports",
      "Priority class booking",
      "Access to premium equipment",
      "Monthly body composition analysis",
    ],
  },
  {
    name: "Gold",
    monthly: 4999,
    popular: false,
    description: "Premium experience with unlimited training.",
    perks: [
      "Everything in Silver",
      "Unlimited personal trainer sessions",
      "Custom meal plans",
      "24/7 gym access",
      "Spa & recovery sessions",
      "VIP lounge access",
      "Guest passes (2 per month)",
    ],
  },
  {
    name: "Platinum",
    monthly: 7999,
    popular: false,
    description: "Ultimate fitness experience with dedicated trainer.",
    perks: [
      "Everything in Gold",
      "Dedicated personal trainer",
      "Home workout plans",
      "Nutritionist consultations",
      "Physiotherapy sessions",
      "Exclusive events & workshops",
      "Unlimited guest passes",
      "Complimentary supplements",
    ],
  },
] as const;

export const TMF_TESTIMONIALS = [
  {
    name: "Hemant Dobriyal",
    tier: "Platinum Member · Trainer: Rahemath Khan",
    quote:
      "My fitness journey with TEAM MUSCLE FITNESS has been absolutely incredible! Starting with the Platinum pack and personal training changed everything.",
    tenure: "Member for 8 months",
  },
  {
    name: "Rahul Sharma",
    tier: "Gold Member",
    quote:
      "TEAM MUSCLE FITNESS has completely transformed my life! The trainers are incredibly knowledgeable and supportive.",
    tenure: "Member for 6 months",
  },
  {
    name: "Priya Patel",
    tier: "Silver Member",
    quote:
      "Best gym in Hyderabad! The facilities are top-notch and the community is amazing. Personal training sessions helped me stay consistent.",
    tenure: "Member for 4 months",
  },
  {
    name: "Vikram Reddy",
    tier: "Gold Member",
    quote:
      "I've been a member for over a year now and can't imagine going anywhere else. The equipment is always well-maintained.",
    tenure: "Member for 12 months",
  },
  {
    name: "Anita Desai",
    tier: "Basic Member",
    quote:
      "The yoga and flexibility classes are fantastic! I've improved my posture and reduced back pain significantly.",
    tenure: "Member for 3 months",
  },
  {
    name: "Arjun Nair",
    tier: "Silver Member",
    quote:
      "The HIIT classes are intense but so rewarding! I've gained incredible strength and endurance.",
    tenure: "Member for 8 months",
  },
] as const;
