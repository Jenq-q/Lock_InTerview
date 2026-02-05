"use client";

import Link from 'next/link';
import LoginSignup from '@/components/LoginSignup';
import Button from '@/components/Button';
import styles from './signup.module.css';
import { useRouter } from "next/navigation";

export default function SignUp() {
    const router = useRouter();
  return (
    <div className={styles.signin}>
      <div className={styles.bar}>
        <h1 className={styles.barText}>
          Hello There!
        </h1>
        <div className={styles.return}>
          <Link href="/">Back</Link>
        </div>
      </div>
      <div className={styles.signBox}>
            <div className={styles.container}>
              <h1>Sign Up</h1>
              <span>Welcome back. Please sign-in to your account</span>
              <h3>Full Name</h3>
              <LoginSignup typeName={"text"}/>
              <h3>Email</h3>
              <LoginSignup typeName={"email"}/>
              <h3>Username</h3>
              <LoginSignup typeName={"text"}/>
              <h3>Password</h3>
              <LoginSignup typeName={"password"}/>
            </div>
            <div className={styles.btn}>
            <Link href="/dashboard">
                <Button onclick={() => router.push("/dashboard")} btn_name={"Sign Up"}/>
            </Link>
        </div>
        <div className={styles.footerText}>
          Already have an account? <a href="/sign_in">Sign-in</a>
        </div>
        </div>
        {/* <div className={styles.options}>
          <label>
            <input type="checkbox" />
            <span>Remember me</span>
          </label>
          <a href="#">Forgot Password?</a>
        </div> */}
      </div>
  );
}
