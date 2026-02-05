import LoginSignup from "./LoginSignup";
import styles from './signin.module.css';

function Form() {
    return(
        <div className={styles.conatiner}>
            <h1>Sign In</h1>
            <span>Welcome back. Please sign-in to your account</span>
            <label htmlFor="username">Username</label>
            <LoginSignup typeName={"text"}/>
            <h3>Password</h3>
            <LoginSignup typeName={"password"}/>
          </div>
    );
}
export default Form;