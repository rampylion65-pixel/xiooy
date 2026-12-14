import { AnimatePresence, motion } from "framer-motion";
import { Route, Routes, useLocation } from "react-router-dom";
import { Nav } from "./components/Nav";
import { Footer } from "./components/Footer";
import Home from "./routes/Home";
import Founder from "./routes/Founder";
import Privacy from "./routes/Privacy";
import Terms from "./routes/Terms";
import Dmca from "./routes/Dmca";
import NotFound from "./routes/NotFound";
export default function App() {
  const location = useLocation();
  return <div className="min-h-screen"><Nav /><AnimatePresence mode="wait"><motion.main key={location.pathname} initial={{opacity:0,y:8}} animate={{opacity:1,y:0}} exit={{opacity:0,y:-5}} transition={{duration:.2}}><Routes location={location}><Route path="/" element={<Home/>}/><Route path="/founder" element={<Founder/>}/><Route path="/privacy" element={<Privacy/>}/><Route path="/terms" element={<Terms/>}/><Route path="/dmca" element={<Dmca/>}/><Route path="*" element={<NotFound/>}/></Routes></motion.main></AnimatePresence><Footer /></div>;
}
