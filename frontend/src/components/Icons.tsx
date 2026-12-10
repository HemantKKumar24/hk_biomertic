import {
  Activity,
  ArrowUpRight,
  Award,
  Bolt,
  Calendar,
  CalendarDays,
  Camera,
  CheckCircle2,
  ChevronRight,
  Clock,
  Code2,
  CreditCard,
  Dumbbell,
  ExternalLink,
  Flame,
  HeartPulse,
  Lock,
  LogIn,
  LogOut,
  Mail,
  MapPin,
  Menu,
  MessageCircle,
  Phone,
  QrCode,
  ShieldCheck,
  Sparkles,
  Target,
  TrendingUp,
  Trophy,
  UserCheck,
  Users,
  Utensils,
  X,
  Zap,
} from "lucide-react";

export type IconName = "dumbbell" | "check" | "users" | "clock" | "calendar" | "bolt";

export function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  switch (name) {
    case "dumbbell":
      return <Dumbbell className="icon" size={size} aria-hidden="true" />;
    case "check":
      return <CheckCircle2 className="icon" size={size} aria-hidden="true" />;
    case "users":
      return <Users className="icon" size={size} aria-hidden="true" />;
    case "clock":
      return <Clock className="icon" size={size} aria-hidden="true" />;
    case "calendar":
      return <Calendar className="icon" size={size} aria-hidden="true" />;
    case "bolt":
      return <Zap className="icon" size={size} aria-hidden="true" />;
  }
}

export {
  Activity,
  ArrowUpRight,
  Award,
  Bolt,
  Calendar,
  CalendarDays,
  Camera,
  CheckCircle2,
  ChevronRight,
  Clock,
  Code2,
  CreditCard,
  Dumbbell,
  ExternalLink,
  Flame,
  HeartPulse,
  Lock,
  LogIn,
  LogOut,
  Mail,
  MapPin,
  Menu,
  MessageCircle,
  Phone,
  QrCode,
  ShieldCheck,
  Sparkles,
  Target,
  TrendingUp,
  Trophy,
  UserCheck,
  Users,
  Utensils,
  X,
  Zap,
};
