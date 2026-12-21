import { it as test } from "node:test";
import assert from "node:assert/strict";
import { padTheme } from "./ProgramsPage";
import type { Program } from "../services/platform";

const program = (category: string): Program => ({
  id: category,
  name: category,
  description: "",
  company: "FIN",
  category,
  status: "open",
  location: "Accra",
  duration: "12 weeks",
  skills: [],
  deadline: null,
});

test("program pads use blue for internships and green for Work and Study", () => {
  for (const category of ["Internship", "Technology", "Finance", "Health", "Marketing", "Data"]) {
    assert.equal(padTheme(program(category)).colour, "blue", category);
  }
  for (const category of ["Work and Study", "Study and Work", "Work & Study", "work-study"]) {
    assert.equal(padTheme(program(category)).colour, "green", category);
  }
});
