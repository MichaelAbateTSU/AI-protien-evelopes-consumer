export type Article = {
  slug: string;
  title: string;
  summary: string;
  reviewed: { by: string; on: string } | null;
  sections: { heading: string; body: string[] }[];
};

/** Set `reviewed` only after a qualified person has checked the text. Drafts are not indexed. */
export const ARTICLES: Article[] = [
  {
    slug: "what-is-encapsulation",
    title: "What is skincare encapsulation?",
    summary: "Tiny capsules, what they are made of, and what they do not tell you.",
    reviewed: null,
    sections: [
      {
        heading: "The basic idea",
        body: [
          "Encapsulation means surrounding one ingredient with a thin shell of another material. Manufacturers may use it to separate ingredients, change how a product feels, or slow down how an ingredient is released.",
        ],
      },
      {
        heading: "Protein envelopes",
        body: [
          "When the shell is made from a protein, such as silk or a plant protein, we call it a protein envelope. The protein has to form the shell. A cream that lists silk or collagen as an ingredient contains protein, but that alone does not make it encapsulated.",
          "Liposomes are usually made from lipids, and some capsules are made from materials such as agar. Those are not protein envelopes. None of this has anything to do with viruses.",
        ],
      },
      {
        heading: "Does it work better?",
        body: [
          "The word on a label does not answer that. It depends on the finished product, how it was made and how it was tested. Ask whether the finished product was compared with a similar one without capsules.",
        ],
      },
    ],
  },
  {
    slug: "claims-and-evidence",
    title: "How to read a skincare claim",
    summary: "The difference between how skin looks and what a medicine does.",
    reviewed: null,
    sections: [
      {
        heading: "Appearance or treatment",
        body: [
          "In the United States, a cosmetic is meant to cleanse or change how you look. A product meant to treat a disease, or to change how the body works, is generally regulated as a drug. A product can be both.",
          "That is why we talk about how products feel and look, and why we do not recommend cosmetics for medical conditions.",
        ],
      },
      {
        heading: "Questions worth asking",
        body: [
          "Was the finished product tested, or only one ingredient in it? Was it compared with anything? How many people took part? Who paid for the test?",
        ],
      },
    ],
  },
  {
    slug: "simple-routine",
    title: "How many products do you need?",
    summary: "Start with what you will use, then add only what earns its place.",
    reviewed: null,
    sections: [
      {
        heading: "Start small",
        body: [
          "A cleanser and a moisturizer you like using are a reasonable place to start. Add one new product at a time so you can tell which one you like, and which one you do not.",
          "Sunscreen is also worth thinking about. In the United States it is regulated as an over-the-counter drug, so it is outside what this site recommends. A pharmacist or medical professional can help you choose one.",
        ],
      },
      {
        heading: "If your skin reacts",
        body: [
          "Stop using the product. If the reaction is severe or gets worse, contact a medical professional.",
        ],
      },
    ],
  },
];
