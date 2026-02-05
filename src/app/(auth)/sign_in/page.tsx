"use client";

import Link from 'next/link';
import LoginSignup from '@/components/LoginSignup';
import Button from '@/components/Button';
import styles from './signin.module.css';
import { useRouter } from "next/navigation";

export default function SignIn() {
    const router = useRouter();
  return (
    <div className={styles.signin}>
      <div className={styles.bar}>
        <h1 className={styles.barText}>
          Welcome Back!
        </h1>
        <div className={styles.return}>
          <Link href="/">Back</Link>
        </div>
      </div>
      <div className={styles.signBox}>
          <div className={styles.container}>
            <h1>Sign In</h1>
            <span>Welcome back. Please sign-in to your account</span><br/>
            <h3>Username</h3>
            <LoginSignup typeName={"text"}/>
            <h3>Password</h3>
            <LoginSignup typeName={"password"}/>
          </div>
        {/* <div className={styles.options}>
          <label>
            <input type="checkbox" />
            <span>Remember me</span>
          </label>
          <a href="#">Forgot Password?</a>
        </div> */}
        <div className={styles.btn}>
            <Link href="/dashboard">
                <Button onclick={() => router.push("/dashboard")} btn_name={"Sign In"}/>
            </Link>
        </div>
        <div className={styles.footerText}>
          Don’t have an account? <a href="/sign_up">Sign-up</a>
        </div>
      </div>
    </div>
  );
}
