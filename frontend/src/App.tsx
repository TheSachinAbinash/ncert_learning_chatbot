import React, { useState, useEffect, useRef } from 'react';
import { Container, Form, Button, Card, ListGroup, Row, Col, Spinner, Accordion } from 'react-bootstrap';
import ReactMarkdown from 'react-markdown';
import './App.css';

interface Message {
  text: string;
  sender: 'user' | 'bot';
  isAccordion?: boolean;
  title?: string;
}

type Subject = "Physics" | "Chemistry" | "Biology";
type Action = "Summarize" | "Quiz" | "Ask";

function App() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [subject, setSubject] = useState<Subject>('Physics');
  const [action, setAction] = useState<Action>('Ask');
  const [loading, setLoading] = useState(false);
  const [timer, setTimer] = useState(0);
  const timerRef = useRef<NodeJS.Timeout | null>(null);

  useEffect(() => {
    if (loading) {
      timerRef.current = setInterval(() => {
        setTimer(prevTimer => prevTimer + 1);
      }, 1000);
    } else {
      if (timerRef.current) {
        clearInterval(timerRef.current);
      }
      setTimer(0);
    }
    return () => {
      if (timerRef.current) {
        clearInterval(timerRef.current);
      }
    };
  }, [loading]);

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (input.trim() === '') return;

    const userMessage: Message = { text: input, sender: 'user' };
    setMessages(prevMessages => [...prevMessages, userMessage]);
    const currentInput = input;
    setInput('');
    setLoading(true);

    try {
      const response = await fetch('http://localhost:5000/api/chat', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          message: currentInput,
          subject: subject,
          action: action.toLowerCase(),
        }),
      });

      if (!response.ok) {
        throw new Error('Network response was not ok');
      }

      const data = await response.json();

      if (data.type === 'quiz' && data.response.questions) {
        const questionsMessage: Message = { text: data.response.questions, sender: 'bot' };
        setMessages(prevMessages => [...prevMessages, questionsMessage]);
        if (data.response.answers) {
          const answersMessage: Message = { 
            text: data.response.answers,
            sender: 'bot',
            isAccordion: true,
            title: "View Answers"
          };
          setMessages(prevMessages => [...prevMessages, answersMessage]);
        }
      } else {
        const botMessage: Message = { text: data.response, sender: 'bot' };
        setMessages(prevMessages => [...prevMessages, botMessage]);
      }

    } catch (error) {
      console.error('There was a problem with the fetch operation:', error);
      const errorMessage: Message = { text: 'Error: Could not connect to the server.', sender: 'bot' };
      setMessages(prevMessages => [...prevMessages, errorMessage]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <Container className="d-flex flex-column vh-100 justify-content-center align-items-center">
      <Card className="chat-card">
        <Card.Header as="h5">NCERT Learning Chatbot</Card.Header>
        <Card.Body className="chat-body">
          <ListGroup className="flex-grow-1 overflow-auto">
            {messages.map((msg, index) => (
              <ListGroup.Item
                key={index}
                className={`d-flex ${
                  msg.sender === 'user' ? 'justify-content-end' : 'justify-content-start'
                }`}
              >
                <div
                  className={`p-2 rounded message-bubble ${
                    msg.sender === 'user' ? 'bg-primary text-white' : 'bg-light'
                  }`}
                >
                  {msg.isAccordion ? (
                    <Accordion>
                      <Accordion.Item eventKey="0">
                        <Accordion.Header>{msg.title}</Accordion.Header>
                        <Accordion.Body>
                          <ReactMarkdown>{msg.text}</ReactMarkdown>
                        </Accordion.Body>
                      </Accordion.Item>
                    </Accordion>
                  ) : (
                    <ReactMarkdown>{msg.text}</ReactMarkdown>
                  )}
                </div>
              </ListGroup.Item>
            ))}
            {loading && (
              <ListGroup.Item className="d-flex justify-content-start">
                <div className="p-2 rounded bg-light message-bubble">
                  <Spinner animation="border" size="sm" />
                  <span className="ms-2">Generating response... ({timer}s)</span>
                </div>
              </ListGroup.Item>
            )}
          </ListGroup>
        </Card.Body>
        <Card.Footer>
          <Row className="mb-2">
            <Col>
              <Form.Group controlId="subjectSelect">
                <Form.Label>Subject</Form.Label>
                <Form.Select value={subject} onChange={e => setSubject(e.target.value as Subject)} disabled={loading}>
                  <option>Physics</option>
                  <option>Chemistry</option>
                  <option>Biology</option>
                </Form.Select>
              </Form.Group>
            </Col>
            <Col>
              <Form.Group controlId="actionSelect">
                <Form.Label>Action</Form.Label>
                <Form.Select value={action} onChange={e => setAction(e.target.value as Action)} disabled={loading}>
                  <option>Ask</option>
                  <option>Summarize</option>
                  <option>Quiz</option>
                </Form.Select>
              </Form.Group>
            </Col>
          </Row>
          <Form onSubmit={handleSubmit} className="d-flex">
            <Form.Control
              type="text"
              placeholder="Type your message..."
              value={input}
              onChange={e => setInput(e.target.value)}
              disabled={loading}
            />
            <Button variant="primary" type="submit" className="ms-2" disabled={loading}>
              Send
            </Button>
          </Form>
        </Card.Footer>
      </Card>
    </Container>
  );
}

export default App;