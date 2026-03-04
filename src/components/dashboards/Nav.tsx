"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Button from "../Button";
import styles from '../../app/styles/dashboard/nav.module.css';


export default function Nav() {
  const router = useRouter();
  
  return (
    <nav className={styles.dashNav}>
        <h3 className="logo">Lock-Interview</h3>
      <div className="navList">
        {/* <Link href="/#">
          <Image
              src="/user.png"
              width={50}
              height={50}
              alt="user-icon"
          />
        </Link> */}
        <Link href="/">
        <Button btn_name="logout"/>
        </Link>
      </div>
    </nav>
  );
}
