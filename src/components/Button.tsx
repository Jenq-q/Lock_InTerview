import styles from '../app/styles/button.module.css';

function Button(props: any) {
  return (
    <button className="btn" onClick={props.onClick}>
      {props.btn_name}
    </button>
  );
}

export default Button;
