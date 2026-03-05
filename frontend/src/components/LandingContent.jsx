import Button from './Button';
import Card from './Card';

function Content(){
    return(
        <div className="contentBox">
            <div className="title">
                <h1>Lock-InTerview</h1>
                <span>Ace Your Data Science Interviews — With Your Voice</span>
                <p>Lock-InTerview is a CV- and role-based voice interview platform that simulates real data science interviews, 
                    helping you practice smarter, speak confidently, and get job-ready faster. Lock-InTerview is an AI-powered web application 
                    designed for aspiring data scientists and professionals preparing for technical interviews. By analyzing your CV and target
                    role, we generate realistic voice-based interviews that adapt to your skills, experience, and job requirements.No generic questions. No guesswork. Just focused, role-specific practice.
                </p>
                <div className="btns">
                    <Button btn_name={"Start Practicing"}/>
                </div>
            </div>
            <div className="cardSection">
                <Card emo={"📄"} heading={"Upload Your CV"} contentDesc={"Create a clean and up-to-date CV."}/>
                <Card emo={"👩🏽‍💼"} heading={"Role-Based Interview Generation"} contentDesc={"Our system analyzes your skills, projects, and experience to generate relevant interview questions."}/>
                <Card emo={"🎙️"} heading={"Voice Interview Simulation"} contentDesc={"Answer questions using your voice — just like in a real interview."}/>
                <Card emo={"📝"} heading={"Smart Feedback & Insights"} contentDesc={"Receive structured feedback on technical accuracy, clarity, confidence, and areas for improvement."}/>
            </div>
            <div className="title">
                <h1>Make your next job interview stress-free.</h1>
            </div>
        </div>
    );
}

export default Content;