// Groups in KL and Selangor that take volunteers all year round. Hand-picked: add or remove freely.
export type VolunteerOrg = { name: string; note: string; link: string };

export const VOLUNTEER_GROUPS: { cause: string; orgs: VolunteerOrg[] }[] = [
  {
    cause: "Food and the homeless",
    orgs: [
      { name: "Kechara Soup Kitchen", note: "Pack, sort and hand out food in Kuala Lumpur", link: "https://www.kecharasoupkitchen.com/volunteer/klang-valley/" },
      { name: "PERTIWI Soup Kitchen", note: "Pack and serve hot meals at street sites", link: "https://pertiwi.org.my/" },
      { name: "Street Feeders of KL", note: "Evening walks handing out food", link: "https://www.streetfeeders.com/" },
    ],
  },
  {
    cause: "Children and education",
    orgs: [
      { name: "Yayasan Chow Kit", note: "Tutoring and activities for children and teens", link: "https://yck.org.my/volunteer-with-yck/" },
      { name: "Dignity for Children", note: "Teaching help and tutoring", link: "https://dignityforchildren.org/" },
      { name: "Yayasan Generasi Gemilang", note: "Tutoring and mentoring for low-income children", link: "https://www.gengemilang.org/" },
      { name: "YMCA Kuala Lumpur", note: "Youth activities and community outreach", link: "https://ymcakl.com/volunteer/" },
    ],
  },
  {
    cause: "Animals",
    orgs: [
      { name: "SPCA Selangor", note: "Dog walking, cat care and adoption days", link: "https://spca.org.my/" },
      { name: "PAWS", note: "Help at a dog and cat shelter", link: "https://www.paws.org.my/volunteer/" },
      { name: "KL Pooch Resort and Rescue", note: "Dog care and walking at a rescue shelter", link: "https://www.klpoochresortandrescue.org/" },
    ],
  },
  {
    cause: "Environment",
    orgs: [
      { name: "Free Tree Society", note: "Potting seedlings and caring for plants", link: "https://www.freetreesociety.org/" },
      { name: "Trash Hero Kuala Lumpur", note: "Weekly clean-ups", link: "https://trashhero.org/network/trash-hero-kuala-lumpur/" },
    ],
  },
  {
    cause: "Community and health",
    orgs: [
      { name: "Tzu Chi Malaysia", note: "Recycling, home visits and aid handouts", link: "https://tzuchi.my/en/join-us/become-volunteer" },
      { name: "Malaysian Red Crescent", note: "First aid, disaster relief and event medical teams", link: "https://www.redcrescent.org.my/" },
      { name: "Befrienders KL", note: "Emotional support by phone (training given)", link: "https://befrienders.org.my/get-involved/" },
      { name: "EPIC Homes", note: "Weekend house builds with Orang Asli families", link: "https://www.epichome.org/" },
      { name: "PichaEats", note: "Event help and packing with refugee chefs", link: "https://www.pichaeats.com/" },
      { name: "Yayasan Sejahtera", note: "Skills-based roles: design, research, photography", link: "https://sejahtera.my/volunteer/" },
      { name: "KL Festival", note: "Help at the city's arts festival", link: "https://www.klfestival.com.my/support/volunteer" },
    ],
  },
];