function Card(props){
    return(
         <div className="container">
            <span>{props.emo}</span>
            <h3>{props.heading}</h3>
            <p>{props.contentDesc}</p>
         </div>
    );
}

export default Card;