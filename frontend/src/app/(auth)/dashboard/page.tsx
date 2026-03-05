import Nav from "@/components/dashboards/Nav";
import DashContent from "../../../components/dashboards/DashContent";
import Footer from "../../../components/Footer";
import styles from './dashboard.module.css';

function Dashboard() {
  return (
    <div className={styles.dashboard}>
        <Nav/>
        <DashContent/>
        <Footer/>
    </div>
  )
}

export default Dashboard;