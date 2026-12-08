"""Seed the question bank, topics and exam sets.

Idempotent: rows are matched by natural key (topic name+part, question text+part,
exam set name) and only missing rows are inserted, so it is safe to re-run.
Run after the schema exists:  alembic upgrade head && python seed_questions.py
"""

import json

from app.core.database import SessionLocal
from app.models.sqlalchemy_models import ExamSet, Question, Topic

PART1_DATA = [
    {
        "topic": "Hometown",
        "questions": [
            "Where is your hometown?",
            "What do you like most about your hometown?",
            "Is it a good place for young people to live?",
            "How has your hometown changed in recent years?"
        ]
    },
    {
        "topic": "Work or Study",
        "questions": [
            "Do you work or are you a student?",
            "What do you like most about your job/studies?",
            "What are your future plans for your career/education?",
            "Why did you choose that subject/job?"
        ]
    },
    {
        "topic": "Daily Routine",
        "questions": [
            "What is your favorite part of the day?",
            "Do you prefer to work in the morning or evening?",
            "What do you usually do on weekends?",
            "Did you have the same routine when you were a child?"
        ]
    },
    {
        "topic": "Technology",
        "questions": [
            "What kind of technology do you use every day?",
            "How has technology changed the way you communicate?",
            "Do you think technology makes our lives easier or more complicated?",
            "What is one piece of technology you couldn't live without?"
        ]
    },
    {
        "topic": "Leisure Time",
        "questions": [
            "What do you do in your free time?",
            "Do you prefer to spend your free time alone or with others?",
            "Are there any new hobbies you would like to try?",
            "How important is it to have free time?"
        ]
    },
    {
        "topic": "Sports",
        "questions": [
            "Do you like sports?",
            "What kind of sports are popular in your country?",
            "Did you play sports when you were a child?",
            "Do you prefer watching sports or playing them?"
        ]
    },
    {
        "topic": "Cultures and Traditions",
        "questions": [
            "What is your favorite festival or holiday?",
            "How do people celebrate traditional festivals in your country?",
            "Do you think it's important to maintain traditions?",
            "How have festivals changed over time?"
        ]
    },
    {
        "topic": "Environment",
        "questions": [
            "Do you try to recycle in your daily life?",
            "What do you think is the biggest environmental problem in your city?",
            "What can individuals do to help protect the environment?",
            "Did you learn about the environment at school?"
        ]
    },
    {
        "topic": "Food and Dining",
        "questions": [
            "Do you like cooking?",
            "What is your favorite meal of the day?",
            "Do you prefer eating at home or at a restaurant?",
            "Is there any food you don't like?"
        ]
    },
    {
        "topic": "Travel",
        "questions": [
            "Do you like traveling?",
            "Where would you like to travel in the future?",
            "What was the most interesting place you've ever visited?",
            "How do you prefer to travel?"
        ]
    },
    {
        "topic": "Reading",
        "questions": [
            "Do you like reading books?",
            "What kind of books do you prefer?",
            "Did you read much when you were a child?",
            "Do you prefer reading physical books or e-books?"
        ]
    },
    {
        "topic": "Music",
        "questions": [
            "What kind of music do you like?",
            "How do you listen to music?",
            "Did you learn to play a musical instrument as a child?",
            "Do you think music is important in our lives?"
        ]
    }
]

PART2_DATA = [
    {
        "topic": "Describe a book you have recently read.",
        "bullets": [
            "what the book is",
            "who wrote it",
            "what it is about",
            "and explain why you liked or disliked it."
        ]
    },
    {
        "topic": "Describe a place you have visited that you would like to go back to.",
        "bullets": [
            "where the place is",
            "when you went there",
            "what you did there",
            "and explain why you want to visit it again."
        ]
    },
    {
        "topic": "Describe a person who has influenced you significantly.",
        "bullets": [
            "who the person is",
            "how you know them",
            "what kind of person they are",
            "and explain how they have influenced you."
        ]
    },
    {
        "topic": "Describe a beautiful city you have visited.",
        "bullets": [
            "where it is",
            "when you went there",
            "what you did there",
            "and explain why you think it is beautiful."
        ]
    },
    {
        "topic": "Describe a time when you were very busy.",
        "bullets": [
            "when it was",
            "what you had to do",
            "how you managed your time",
            "and explain how you felt about it."
        ]
    },
    {
        "topic": "Describe a special gift you gave to someone.",
        "bullets": [
            "who you gave it to",
            "what the gift was",
            "why you chose it",
            "and explain how the person felt about it."
        ]
    },
    {
        "topic": "Describe an important decision you made in your life.",
        "bullets": [
            "what the decision was",
            "when you made it",
            "why you made it",
            "and explain how it has impacted your life."
        ]
    },
    {
        "topic": "Describe a website you visit frequently.",
        "bullets": [
            "what the website is",
            "how you found it",
            "what you use it for",
            "and explain why you like it."
        ]
    }
]

PART3_DATA = [
    {
        "topic": "Education & Career",
        "questions": [
            "To what extent should the government be responsible for education?",
            "Is it more important to have academic qualifications or practical experience?",
            "How has the job market changed in your country in the last decade?",
            "Should children be allowed to choose their own subjects at school?"
        ]
    },
    {
        "topic": "Environment",
        "questions": [
            "What are the most serious environmental problems in the world today?",
            "Whose responsibility is it to protect the environment?",
            "How can individuals contribute to environmental protection?",
            "Do you think international cooperation is necessary to solve climate change?"
        ]
    },
    {
        "topic": "Technology and Society",
        "questions": [
            "How has technology changed the way people socialize?",
            "Do you think technology makes our lives better or worse?",
            "What are the potential risks of AI and automation?",
            "How can we ensure that technology is used ethically?"
        ]
    },
    {
        "topic": "Globalization",
        "questions": [
            "What are the benefits and drawbacks of globalization?",
            "How has globalization affected traditional cultures?",
            "Is it important to preserve local industries in a globalized world?",
            "How does globalization influence international relations?"
        ]
    },
    {
        "topic": "Social Media",
        "questions": [
            "How has social media impacted personal relationships?",
            "Do you think social media is a reliable source of information?",
            "What are the psychological effects of social media use?",
            "Should social media platforms be regulated by the government?"
        ]
    },
    {
        "topic": "Health and Wellness",
        "questions": [
            "What are the main health challenges facing the world today?",
            "How can modern society promote a healthier lifestyle?",
            "Do you think physical health is more important than mental health?",
            "To what extent is the government responsible for public health?"
        ]
    },
    {
        "topic": "Tourism",
        "questions": [
            "How does tourism affect local communities and economies?",
            "What are the environmental impacts of modern tourism?",
            "Do you think sustainable tourism is possible?",
            "How should countries balance the benefits of tourism with its drawbacks?"
        ]
    },
    {
        "topic": "Cultural Identity",
        "questions": [
            "What factors contribute to a person's cultural identity?",
            "How does cultural identity influence behavior and values?",
            "Is it possible for someone to have more than one cultural identity?",
            "How can societies promote cultural understanding and tolerance?"
        ]
    }
]

EXAM_SETS_DATA = [
    {
        "name": "Set 1: Home & Travel",
        "description": "Focuses on personal background and travel experiences.",
        "p1_topic": "Hometown",
        "p2_topic": "Describe a beautiful city you have visited.",
        "p3_topic": "Tourism",
        "difficulty": "easy",
        "tag": "Forecast Q2/2026"
    },
    {
        "name": "Set 2: Education & Career",
        "description": "Discussion about studies, work, and future aspirations.",
        "p1_topic": "Work or Study",
        "p2_topic": "Describe an important decision you made in your life.",
        "p3_topic": "Education & Career",
        "difficulty": "medium",
        "tag": "Forecast Q2/2026"
    },
    {
        "name": "Set 3: Technology & Society",
        "description": "Deep dive into digital life and social impacts.",
        "p1_topic": "Technology",
        "p2_topic": "Describe a website you visit frequently.",
        "p3_topic": "Social Media",
        "difficulty": "hard",
        "tag": "Forecast Q1/2026"
    },
    {
        "name": "Set 4: Lifestyle & Hobbies",
        "description": "Conversations about daily life, reading, and interests.",
        "p1_topic": "Daily Routine",
        "p2_topic": "Describe a book you have recently read.",
        "p3_topic": "Cultural Identity",
        "difficulty": "medium",
        "tag": "Forecast Q1/2026"
    },
    {
        "name": "Set 5: Environment & Future",
        "description": "Global challenges and environmental awareness.",
        "p1_topic": "Environment",
        "p2_topic": "Describe a place you have visited that you would like to go back to.",
        "p3_topic": "Environment",
        "difficulty": "hard",
        "tag": "General Pool"
    },
    {
        "name": "Set 6: Art & Creativity",
        "description": "Discussing art galleries, hobbies, and the role of creativity in society.",
        "p1_topic": "Leisure Time",
        "p2_topic": "Describe a special gift you gave to someone.",
        "p3_topic": "Cultural Identity",
        "difficulty": "medium",
        "tag": "Forecast Q2/2026"
    },
    {
        "name": "Set 7: Science & Discovery",
        "description": "Exploration of scientific impact and personal learning journeys.",
        "p1_topic": "Technology",
        "p2_topic": "Describe an important decision you made in your life.",
        "p3_topic": "Technology and Society",
        "difficulty": "hard",
        "tag": "Forecast Q1/2026"
    },
    {
        "name": "Set 8: Reading & Knowledge",
        "description": "Deep dive into literacy, books, and the evolution of reading habits.",
        "p1_topic": "Reading",
        "p2_topic": "Describe a book you have recently read.",
        "p3_topic": "Education & Career",
        "difficulty": "easy",
        "tag": "Forecast Q2/2026"
    },
    {
        "name": "Set 9: Sports & Health",
        "description": "Conversations about physical activity, popular sports, and healthy living.",
        "p1_topic": "Sports",
        "p2_topic": "Describe a place you have visited that you would like to go back to.",
        "p3_topic": "Health and Wellness",
        "difficulty": "medium",
        "tag": "Forecast Q1/2026"
    },
    {
        "name": "Set 10: Digital Life",
        "description": "Examining social media, websites, and the impact of the internet.",
        "p1_topic": "Technology",
        "p2_topic": "Describe a website you visit frequently.",
        "p3_topic": "Social Media",
        "difficulty": "hard",
        "tag": "Forecast Q2/2026"
    }
]

# Smaller starter set that used to live in the original seeder (kept so no data is lost).
LEGACY_TOPICS = [
    ("Home & Accommodation", 1, "Questions about where you live."),
    ("Work & Education", 1, "Questions about your job or studies."),
    ("Free Time & Hobbies", 1, "Questions about what you do for fun."),
    ("People & Relationships", 2, "Describe influential people."),
    ("Books & Media", 2, "Describe books or movies."),
    ("Technology in Society", 3, "Discussion on tech impact."),
    ("Education Systems", 3, "Discussion on school and learning."),
]

_PERSON_CUE = {
    "topic": "A person who influenced you",
    "bullets": ["Who they are", "How you met", "What they are like", "Explain how they influenced you"],
}
_FAMOUS_CUE = {
    "topic": "A famous person you want to meet",
    "bullets": ["Who they are", "What they are famous for", "Why you want to meet them", "What you would ask them"],
}
_BOOK_CUE = {
    "topic": "A book you recently read",
    "bullets": ["What it is", "When you read it", "What it is about", "Explain why you enjoyed it"],
}

# (part, topic name, question text, cue card dict or None)
LEGACY_QUESTIONS = [
    (1, "Home & Accommodation", "What is your hometown like?", None),
    (1, "Home & Accommodation", "Do you live in a house or an apartment?", None),
    (1, "Home & Accommodation", "What do you like most about your home?", None),
    (1, "Work & Education", "Do you work or are you a student?", None),
    (1, "Work & Education", "What are you studying?", None),
    (1, "Work & Education", "Do you prefer to study in the morning or in the afternoon?", None),
    (1, "Free Time & Hobbies", "What do you like to do in your free time?", None),
    (1, "Free Time & Hobbies", "How often do you use social media?", None),
    (1, "Free Time & Hobbies", "Do you enjoy playing sports?", None),
    (2, "People & Relationships", "Describe a person who has influenced you.", _PERSON_CUE),
    (2, "People & Relationships", "Describe a famous person you would like to meet.", _FAMOUS_CUE),
    (2, "Books & Media", "Describe a book you have recently read.", _BOOK_CUE),
    (3, "Technology in Society", "How has technology changed the way people communicate?", None),
    (3, "Technology in Society", "Do you think artificial intelligence will replace human jobs?", None),
    (3, "Education Systems", "Do you think children should be encouraged to read more books?", None),
    (3, "Education Systems", "What are the qualities of a good teacher?", None),
]

# Legacy exam sets, resolved by topic instead of list position: (name, description, difficulty, minutes,
# part-1 topics, part-2 topic, part-3 topic)
LEGACY_EXAM_SETS = [
    ("Bộ đề #1: Home & Work", "Chủ đề nhà ở và công việc.", "easy", 14,
     ["Home & Accommodation", "Work & Education"], "People & Relationships", "Technology in Society"),
    ("Bộ đề #2: Media & Hobby", "Chủ đề sách, phim và sở thích.", "medium", 12,
     ["Free Time & Hobbies"], "Books & Media", "Technology in Society"),
    ("Bộ đề #3: Tech & Education", "Chủ đề công nghệ và giáo dục.", "hard", 15,
     ["Work & Education"], "People & Relationships", "Education Systems"),
]

# Part 2 cue card -> Part 3 topic used to link follow-up questions.
def _p3_theme(p2_text: str) -> str:
    t = p2_text.lower()
    if "city" in t:
        return "Tourism"
    if "decision" in t or "person" in t:
        return "Education & Career"
    if "website" in t:
        return "Technology and Society"
    return "Health and Wellness"


def _get_topic(db, name, part):
    topic = db.query(Topic).filter(Topic.name == name, Topic.part == part).first()
    if topic is None:
        topic = Topic(name=name, part=part)
        db.add(topic)
        db.flush()
    return topic


def _get_question(db, text, part, topic_id, cue_json=None):
    q = db.query(Question).filter(Question.question_text == text, Question.part == part).first()
    if q is None:
        q = Question(question_text=text, part=part, topic_id=topic_id, cue_card_json=cue_json)
        db.add(q)
        db.flush()
        return q, True
    return q, False


def _question_ids(db, part, topic_name=None, text=None, limit=4):
    query = db.query(Question).filter(Question.part == part)
    if text:
        query = query.filter(Question.question_text == text)
    elif topic_name:
        query = query.join(Topic, Question.topic_id == Topic.id).filter(Topic.name == topic_name)
    return [q.id for q in query.order_by(Question.question_text).limit(limit).all()]


def seed():
    db = SessionLocal()
    try:
        added_q = 0

        for item in PART1_DATA:
            topic = _get_topic(db, item["topic"], 1)
            for text in item["questions"]:
                added_q += _get_question(db, text, 1, topic.id)[1]

        cue_topic = _get_topic(db, "Cue Cards", 2)
        for item in PART2_DATA:
            cue = json.dumps({"topic": item["topic"], "bullets": item["bullets"]})
            added_q += _get_question(db, item["topic"], 2, cue_topic.id, cue)[1]

        for item in PART3_DATA:
            topic = _get_topic(db, item["topic"], 3)
            for text in item["questions"]:
                added_q += _get_question(db, text, 3, topic.id)[1]

        for name, part, desc in LEGACY_TOPICS:
            topic = _get_topic(db, name, part)
            if not topic.description:
                topic.description = desc
        for part, topic_name, text, cue in LEGACY_QUESTIONS:
            topic = _get_topic(db, topic_name, part)
            added_q += _get_question(db, text, part, topic.id, json.dumps(cue) if cue else None)[1]
        db.commit()

        # Link Part 3 follow-ups to Part 2 cue cards (only where not already linked).
        for p2 in db.query(Question).filter(Question.part == 2).all():
            p3_topic = db.query(Topic).filter(Topic.part == 3, Topic.name == _p3_theme(p2.question_text)).first()
            if p3_topic:
                for p3 in db.query(Question).filter(Question.topic_id == p3_topic.id).all():
                    if p3.linked_part2_id is None:
                        p3.linked_part2_id = p2.id
        db.commit()

        existing_sets = {name for (name,) in db.query(ExamSet.name).all()}
        added_sets = 0

        def add_set(name, description, difficulty, minutes, ids, tag=None):
            nonlocal added_sets
            if name in existing_sets or not any(ids.values()):
                return
            db.add(ExamSet(
                name=name, description=description, question_ids_json=json.dumps(ids),
                estimated_minutes=minutes, difficulty=difficulty, tag=tag,
            ))
            existing_sets.add(name)
            added_sets += 1

        for es in EXAM_SETS_DATA:
            add_set(
                es["name"], es["description"], es["difficulty"], 14,
                {
                    "part1": _question_ids(db, 1, es["p1_topic"]),
                    "part2": _question_ids(db, 2, text=es["p2_topic"], limit=1),
                    "part3": _question_ids(db, 3, es["p3_topic"]),
                },
                tag=es.get("tag"),
            )
        for name, desc, diff, minutes, p1_topics, p2_topic, p3_topic in LEGACY_EXAM_SETS:
            p1 = [i for t in p1_topics for i in _question_ids(db, 1, t, limit=2)]
            add_set(name, desc, diff, minutes, {
                "part1": p1,
                "part2": _question_ids(db, 2, p2_topic, limit=1),
                "part3": _question_ids(db, 3, p3_topic, limit=4),
            })
        db.commit()
        print(f"Seed complete: {added_q} new questions, {added_sets} new exam sets.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
