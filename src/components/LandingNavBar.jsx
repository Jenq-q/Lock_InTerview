"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import Button from "./Button";
import styles from '../styles/style.module.css';

export default function NavBar() {
  const router = useRouter();
  
  return (
    <nav className={styles.landingNav}>
      <h3 className={styles.logo}>Lock-Interview</h3>
      <div className={styles.navList}>
        <li>about</li>
        <li>features</li>
        <Link href="/sign_in">
          <Button onclick={() => router.push("/sign_in")} btn_name="Sign-in"/>
        </Link>
        <Link href="/sign_up">
          <Button onclick={() => router.push("/sign_up")} btn_name="Sign-up" />
        </Link>
      </div>
    </nav>
  );
}
