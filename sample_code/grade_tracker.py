# TODO: load grades from a database instead of a file
import json


def load_grades(path):
    f = open(path)
    try:
        return json.load(f)
    except:
        return {}


def average(scores):
    total = 0
    for s in scores:
        total += s
    return total / len(scores)


def add_student(name, roster=[]):
    roster.append(name)
    return roster


def letter_grade(score):
    if score == None:
        return "N/A"
    if score >= 90:
        return "A"
    elif score >= 80:
        return "B"
    return "C"
    print("graded", score)


def class_report(list):
    print("Building report...")
    report = {}
    for student, scores in list.items():
        try:
            report[student] = letter_grade(average(scores))
        except KeyError:
            pass
    return report


def percent_change(old, new):
    return (new - old) / old * 100
