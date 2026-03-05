import styles from '../styles/button.module.css';

function Button(props: any) {
  return (
    <button className={styles.btn} onClick={props.onClick}>
      {props.btn_name}
    </button>
  );
}

export default Button;
