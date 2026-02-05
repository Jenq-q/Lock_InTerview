import Button from './Button';
import Card from './Card';

function Content(){
    return(
        <div className="contentBox">
            <div className="title">
                <h1>Lock-In to get that Data Science Job</h1>
                <p>Lorem ipsum dolor sit amet consectetur adipisicing elit. Numquam deserunt ducimus doloremque magni rerum est. Sunt, excepturi autem nam ea maiores animi? Nulla dolor eligendi, eaque iure architecto suscipit quaerat?</p>
                <div className="btns">
                    <Button btn_name={"Start Practicing"}/>
                </div>
            </div>
            <div className="cardSection">
                <Card contentDesc={"start Interview"}/>
                <Card contentDesc={"upload CV"}/>
                <Card contentDesc={"practice questions"}/>
                <Card contentDesc={"receive feedback"}/>
            </div>
        </div>
    );
}

export default Content;